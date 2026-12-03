"""Servicio de importación desde Excel.

Cuatro operaciones sin estado: la plantilla, la vista previa, la confirmación
y el Excel de errores. Nada se guarda hasta que el usuario confirma, y una
fila inválida nunca bloquea a las demás.
"""

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asp import ASP
from app.models.cargo import Cargo
from app.models.cuadro import Cuadro
from app.models.enums import AmbitoCargoEnum
from app.schemas.importacion import (
    FilaPreview,
    PreviewResponse,
    ResumenImportacion,
    TipoImportacion,
)
from app.services.auditoria_service import origen_var
from app.services.importacion.base import Cargos, Contexto, ResultadoFila, clave_nombre
from app.services.importacion.lector import ErrorArchivo, leer_tabla, validar_archivo
from app.services.importacion.normalizacion import clave
from app.services.importacion.plantillas import (
    generar_errores,
    generar_plantilla,
    nombre_plantilla,
)
from app.services.importacion.validador_asp import ValidadorASP
from app.services.importacion.validador_cuadro import ValidadorCuadro


AMBITOS_COMPATIBLES = {
    TipoImportacion.asp: (AmbitoCargoEnum.asp.value, AmbitoCargoEnum.ambos.value),
    TipoImportacion.cuadros: (AmbitoCargoEnum.cuadro.value, AmbitoCargoEnum.ambos.value),
}
AMBITO_EXCLUSIVO = {
    TipoImportacion.asp: AmbitoCargoEnum.cuadro.value,
    TipoImportacion.cuadros: AmbitoCargoEnum.asp.value,
}


def _validador(tipo: TipoImportacion):
    return ValidadorASP() if tipo is TipoImportacion.asp else ValidadorCuadro()


# --- Consultas (aisladas para poder sustituirlas en las pruebas) ----------


async def _cargos_por_ambito(db: AsyncSession, tipo: TipoImportacion) -> Cargos:
    filas = (
        await db.execute(select(Cargo.id, Cargo.nombre, Cargo.ambito).where(Cargo.activo.is_(True)))
    ).all()
    compatibles = AMBITOS_COMPATIBLES[tipo]
    exclusivo = AMBITO_EXCLUSIVO[tipo]

    cargos = Cargos()
    for cargo_id, nombre, ambito in filas:
        destino = cargos.compatibles if ambito in compatibles else cargos.otros
        if ambito == exclusivo or ambito in compatibles:
            destino.setdefault(clave(nombre), (cargo_id, nombre))
    return cargos


async def _ci_existentes(db: AsyncSession, tipo: TipoImportacion) -> dict[str, str]:
    if tipo is TipoImportacion.asp:
        filas = (await db.execute(select(ASP.ci, ASP.nombre, ASP.apellidos))).all()
        return {ci: f"ASP de {nombre} {apellidos}" for ci, nombre, apellidos in filas}

    filas = (
        await db.execute(
            select(Cuadro.ci, Cuadro.nombre, Cuadro.apellidos).where(Cuadro.ci.is_not(None))
        )
    ).all()
    return {ci: f"cuadro de {nombre} {apellidos}" for ci, nombre, apellidos in filas}


async def _nombres_existentes(db: AsyncSession) -> set[str]:
    filas = (await db.execute(select(ASP.nombre, ASP.apellidos))).all()
    return {clave_nombre(nombre, apellidos) for nombre, apellidos in filas}


async def _contexto(db: AsyncSession, tipo: TipoImportacion) -> Contexto:
    contexto = Contexto(
        tipo=tipo,
        cargos=await _cargos_por_ambito(db, tipo),
        ci_existentes=await _ci_existentes(db, tipo),
    )
    if tipo is TipoImportacion.asp:
        contexto.nombres_existentes = await _nombres_existentes(db)
    return contexto


# --- Validación -----------------------------------------------------------


def _marcar_repetidos(resultados: list[ResultadoFila]) -> None:
    """Un CI repetido dentro del archivo invalida todas sus apariciones."""
    por_ci: dict[str, list[ResultadoFila]] = {}
    for resultado in resultados:
        if resultado.ci and not any("ya está registrado" in m for m in resultado.motivos):
            por_ci.setdefault(resultado.ci, []).append(resultado)

    for ci, repetidos in por_ci.items():
        if len(repetidos) < 2:
            continue
        numeros = ", ".join(str(r.fila) for r in repetidos)
        for resultado in repetidos:
            resultado.error(f"El CI {ci} está repetido en el archivo (filas {numeros}).")
            resultado.datos = None


def _validar(tipo: TipoImportacion, tabla, contexto: Contexto) -> list[ResultadoFila]:
    validador = _validador(tipo)
    resultados = [validador.validar(fila, contexto) for fila in tabla.filas]
    _marcar_repetidos(resultados)
    return resultados


def _leer(contenido: bytes, nombre: str | None, tipo: TipoImportacion):
    try:
        validar_archivo(nombre, contenido)
        tabla = leer_tabla(contenido, tipo)
    except ErrorArchivo as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if not tabla.filas:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El archivo no tiene filas de datos debajo de los encabezados.",
        )
    return tabla


def _todas_duplicadas(resultados: list[ResultadoFila]) -> bool:
    return bool(resultados) and all(
        resultado.motivos and all("ya está registrado" in m for m in resultado.motivos)
        for resultado in resultados
    )


# --- API del servicio -----------------------------------------------------


async def plantilla(db: AsyncSession, tipo: TipoImportacion) -> tuple[bytes, str]:
    cargos = await _cargos_por_ambito(db, tipo)
    nombres = sorted({nombre for _, nombre in cargos.compatibles.values()}, key=str.lower)
    return generar_plantilla(tipo, nombres), nombre_plantilla(tipo)


async def previsualizar(
    db: AsyncSession, tipo: TipoImportacion, contenido: bytes, nombre: str | None
) -> PreviewResponse:
    tabla = _leer(contenido, nombre, tipo)
    resultados = _validar(tipo, tabla, await _contexto(db, tipo))
    nuevas = sum(1 for resultado in resultados if resultado.valida)
    return PreviewResponse(
        tipo=tipo,
        total_filas=len(resultados),
        nuevas=nuevas,
        con_error=len(resultados) - nuevas,
        archivo_ya_importado=_todas_duplicadas(resultados),
        filas=[resultado.preview() for resultado in resultados],
    )


async def confirmar(
    db: AsyncSession, tipo: TipoImportacion, contenido: bytes, nombre: str | None
) -> ResumenImportacion:
    tabla = _leer(contenido, nombre, tipo)
    resultados = _validar(tipo, tabla, await _contexto(db, tipo))
    validas = [resultado for resultado in resultados if resultado.valida]

    if not validas:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No hay filas válidas para importar. Descargue el archivo de errores, "
            "corríjalo y vuelva a intentarlo.",
        )

    objetos = [_instanciar(tipo, resultado) for resultado in validas]
    token = origen_var.set("importar")
    try:
        db.add_all(objetos)
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Alguien registró uno de estos datos mientras se importaba. "
            "Vuelva a validar el archivo para ver el estado actual.",
        ) from exc
    finally:
        origen_var.reset(token)

    errores = [resultado.preview() for resultado in resultados if not resultado.valida]
    return ResumenImportacion(
        tipo=tipo,
        total=len(resultados),
        creados=len(validas),
        con_error=len(errores),
        filas_error=errores,
    )


def _instanciar(tipo: TipoImportacion, resultado: ResultadoFila):
    datos = resultado.datos.model_dump()
    if tipo is TipoImportacion.asp:
        return ASP(**datos)

    # El texto legacy del cargo se mantiene sincronizado con el catálogo.
    datos.pop("cargo", None)
    return Cuadro(**datos, cargo=resultado.cargo)


async def errores(tipo: TipoImportacion, filas: list[FilaPreview]) -> tuple[bytes, str]:
    if not filas:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No hay filas con error que exportar.",
        )
    contenido = generar_errores(tipo, filas)
    return contenido, f"errores_{tipo.value}.xlsx"
