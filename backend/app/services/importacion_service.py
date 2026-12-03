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
from app.models.posta import Posta, TurnoPosta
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
from app.services.importacion.validador_cargo import ValidadorCargo
from app.services.importacion.validador_cuadro import ValidadorCuadro
from app.services.importacion.validador_posta import ValidadorPosta
from app.services.importacion.validador_turno import ValidadorTurno


AMBITOS_COMPATIBLES = {
    TipoImportacion.asp: (AmbitoCargoEnum.asp.value, AmbitoCargoEnum.ambos.value),
    TipoImportacion.cuadros: (AmbitoCargoEnum.cuadro.value, AmbitoCargoEnum.ambos.value),
}
AMBITO_EXCLUSIVO = {
    TipoImportacion.asp: AmbitoCargoEnum.cuadro.value,
    TipoImportacion.cuadros: AmbitoCargoEnum.asp.value,
}


VALIDADORES = {
    TipoImportacion.asp: ValidadorASP,
    TipoImportacion.cuadros: ValidadorCuadro,
    TipoImportacion.cargos: ValidadorCargo,
    TipoImportacion.postas: ValidadorPosta,
    TipoImportacion.turnos: ValidadorTurno,
}


def _validador(tipo: TipoImportacion):
    return VALIDADORES[tipo]()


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


async def _cargos_existentes(db: AsyncSession) -> dict[str, tuple[str, str]]:
    """Todos los cargos (activos o no) por nombre normalizado."""
    filas = (await db.execute(select(Cargo.nombre, Cargo.ambito))).all()
    return {clave(nombre): (nombre, ambito) for nombre, ambito in filas}


async def _postas_por_nombre(db: AsyncSession) -> dict[str, tuple[int, str, bool]]:
    filas = (await db.execute(select(Posta.id, Posta.nombre, Posta.activa))).all()
    return {clave(nombre): (posta_id, nombre, activa) for posta_id, nombre, activa in filas}


async def _turnos_por_posta(
    db: AsyncSession,
) -> set[tuple[int, str, str, str]]:
    filas = (
        await db.execute(
            select(
                TurnoPosta.posta_id,
                TurnoPosta.nombre,
                TurnoPosta.hora_inicio,
                TurnoPosta.hora_fin,
            )
        )
    ).all()
    return {
        (posta_id, clave(nombre), f"{inicio.hour:02d}:{inicio.minute:02d}",
         f"{fin.hour:02d}:{fin.minute:02d}")
        for posta_id, nombre, inicio, fin in filas
        if inicio is not None and fin is not None
    }


async def _contexto(db: AsyncSession, tipo: TipoImportacion) -> Contexto:
    if tipo is TipoImportacion.cargos:
        return Contexto(
            tipo=tipo,
            cargos=Cargos(),
            cargos_existentes=await _cargos_existentes(db),
        )
    if tipo is TipoImportacion.postas:
        return Contexto(tipo=tipo, cargos=Cargos(), postas=await _postas_por_nombre(db))
    if tipo is TipoImportacion.turnos:
        return Contexto(
            tipo=tipo,
            cargos=Cargos(),
            postas=await _postas_por_nombre(db),
            turnos_existentes=await _turnos_por_posta(db),
        )

    contexto = Contexto(
        tipo=tipo,
        cargos=await _cargos_por_ambito(db, tipo),
        ci_existentes=await _ci_existentes(db, tipo),
    )
    if tipo is TipoImportacion.asp:
        contexto.nombres_existentes = await _nombres_existentes(db)
    return contexto


# --- Validación -----------------------------------------------------------


def _ya_existe_motivo(motivo: str) -> bool:
    return "ya está registrado" in motivo or "Ya existe" in motivo


def _ya_existe(resultado: ResultadoFila) -> bool:
    """La fila choca con un registro que ya está en la base de datos."""
    return any(_ya_existe_motivo(motivo) for motivo in resultado.motivos)


def _clave_duplicado(resultado: ResultadoFila, tipo: TipoImportacion) -> str | None:
    if tipo in (TipoImportacion.asp, TipoImportacion.cuadros):
        return resultado.ci
    return resultado.clave_unica


def _mensaje_duplicado(
    tipo: TipoImportacion, resultado: ResultadoFila, numeros: str
) -> str:
    if tipo in (TipoImportacion.asp, TipoImportacion.cuadros):
        return f"El CI {resultado.ci} está repetido en el archivo (filas {numeros})."
    if tipo is TipoImportacion.cargos:
        return f"El cargo «{resultado.nombre}» está repetido en el archivo (filas {numeros})."
    if tipo is TipoImportacion.postas:
        return f"La posta «{resultado.nombre}» está repetida en el archivo (filas {numeros})."
    posta = resultado.detalle.get("Posta", "")
    return (
        f"El turno «{resultado.nombre}» de la posta «{posta}» está repetido en el "
        f"archivo (filas {numeros})."
    )


def _marcar_repetidos(resultados: list[ResultadoFila], tipo: TipoImportacion) -> None:
    """Un dato repetido dentro del archivo invalida todas sus apariciones."""
    grupos: dict[str, list[ResultadoFila]] = {}
    for resultado in resultados:
        identificador = _clave_duplicado(resultado, tipo)
        if identificador and not _ya_existe(resultado):
            grupos.setdefault(identificador, []).append(resultado)

    for repetidos in grupos.values():
        if len(repetidos) < 2:
            continue
        numeros = ", ".join(str(r.fila) for r in repetidos)
        mensaje = _mensaje_duplicado(tipo, repetidos[0], numeros)
        for resultado in repetidos:
            resultado.error(mensaje)
            resultado.datos = None


def _avisar_turnos_repetidos(resultados: list[ResultadoFila]) -> None:
    """Mismo nombre de turno en la misma posta con otro horario: aviso."""
    grupos: dict[tuple[str, str], list[ResultadoFila]] = {}
    for resultado in resultados:
        if not resultado.detalle.get("Horario"):
            continue
        posta = resultado.detalle.get("Posta", "")
        nombre = resultado.detalle.get("Turno", "")
        grupos.setdefault((posta, nombre), []).append(resultado)

    for repetidos in grupos.values():
        horarios = {r.detalle.get("Horario") for r in repetidos}
        if len(repetidos) < 2 or len(horarios) < 2:
            continue
        for resultado in repetidos:
            resultado.aviso(
                "Esta posta tiene más de un turno con el mismo nombre en el "
                "archivo; verifique que no sea un duplicado."
            )


def _validar(tipo: TipoImportacion, tabla, contexto: Contexto) -> list[ResultadoFila]:
    validador = _validador(tipo)
    resultados = [validador.validar(fila, contexto) for fila in tabla.filas]
    _marcar_repetidos(resultados, tipo)
    if tipo is TipoImportacion.turnos:
        _avisar_turnos_repetidos(resultados)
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
    """Todo el archivo choca con registros existentes: se avisa en la vista previa."""
    return bool(resultados) and all(
        resultado.motivos and all(_ya_existe_motivo(m) for m in resultado.motivos)
        for resultado in resultados
    )


# --- API del servicio -----------------------------------------------------


async def plantilla(db: AsyncSession, tipo: TipoImportacion) -> tuple[bytes, str]:
    if tipo is TipoImportacion.turnos:
        # Solo las postas activas pueden recibir turnos.
        postas = await _postas_por_nombre(db)
        nombres = sorted(
            {nombre for _, nombre, activa in postas.values() if activa}, key=str.lower
        )
        return generar_plantilla(tipo, postas=nombres), nombre_plantilla(tipo)

    if tipo in (TipoImportacion.asp, TipoImportacion.cuadros):
        cargos = await _cargos_por_ambito(db, tipo)
        nombres = sorted(
            {nombre for _, nombre in cargos.compatibles.values()}, key=str.lower
        )
        return generar_plantilla(tipo, nombres), nombre_plantilla(tipo)

    return generar_plantilla(tipo), nombre_plantilla(tipo)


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

    if tipo is TipoImportacion.cuadros:
        # El texto legacy del cargo se mantiene sincronizado con el catálogo.
        datos.pop("cargo", None)
        return Cuadro(**datos, cargo=resultado.cargo)

    if tipo is TipoImportacion.cargos:
        datos["ambito"] = AmbitoCargoEnum(datos["ambito"]).value
        return Cargo(**datos)

    if tipo is TipoImportacion.postas:
        return Posta(**datos)

    # El turno cruza la medianoche cuando termina antes de empezar.
    datos["cruza_medianoche"] = datos["hora_fin"] < datos["hora_inicio"]
    return TurnoPosta(**datos)


async def errores(tipo: TipoImportacion, filas: list[FilaPreview]) -> tuple[bytes, str]:
    if not filas:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No hay filas con error que exportar.",
        )
    contenido = generar_errores(tipo, filas)
    return contenido, f"errores_{tipo.value}.xlsx"
