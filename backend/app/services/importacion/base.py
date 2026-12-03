"""Piezas comunes de los validadores de importación."""

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from pydantic import ValidationError

from app.core.errores import traducir_error_validacion
from app.schemas.importacion import FilaPreview, TipoImportacion
from app.services.importacion.lector import Fila
from app.services.importacion.normalizacion import clave


@dataclass
class Cargos:
    """Catálogo de cargos activos, indexado por nombre normalizado."""

    compatibles: dict[str, tuple[int, str]] = field(default_factory=dict)
    otros: dict[str, tuple[int, str]] = field(default_factory=dict)


@dataclass
class Contexto:
    tipo: TipoImportacion
    cargos: Cargos
    # CI -> descripción del registro que ya lo usa ("ASP de Ana Pérez").
    ci_existentes: dict[str, str] = field(default_factory=dict)
    # Solo ASP: nombres ya registrados, para avisar de posibles duplicados.
    nombres_existentes: set[str] = field(default_factory=set)


@dataclass
class ResultadoFila:
    fila: int
    ci: str | None = None
    nombre: str | None = None
    apellidos: str | None = None
    cargo: str | None = None
    datos: Any = None
    motivos: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    valores: dict[str, str] = field(default_factory=dict)

    @property
    def valida(self) -> bool:
        return not self.motivos

    def error(self, motivo: str) -> None:
        if motivo not in self.motivos:
            self.motivos.append(motivo)

    def aviso(self, texto: str) -> None:
        if texto not in self.avisos:
            self.avisos.append(texto)

    def preview(self, incluir_valores: bool = True) -> FilaPreview:
        return FilaPreview(
            fila=self.fila,
            ci=self.ci,
            nombre=self.nombre,
            apellidos=self.apellidos,
            cargo=self.cargo,
            estado="nueva" if self.valida else "error",
            motivos=list(self.motivos),
            avisos=list(self.avisos),
            valores=dict(self.valores) if incluir_valores and not self.valida else {},
        )


def texto_valor(valor: Any) -> str:
    """Convierte un valor crudo de Excel a texto para el Excel de errores."""
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "Sí" if valor else "No"
    if isinstance(valor, datetime):
        return valor.strftime("%d/%m/%Y")
    if isinstance(valor, date):
        return valor.strftime("%d/%m/%Y")
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor)


def valores_crudos(fila: Fila) -> dict[str, str]:
    return {campo: texto_valor(valor) for campo, valor in fila.valores.items()}


def clave_nombre(nombre: str, apellidos: str) -> str:
    return clave(f"{nombre} {apellidos}")


def mensajes_validacion(exc: ValidationError, etiquetas: dict[str, str]) -> list[str]:
    """Traduce los errores de Pydantic y les antepone la columna del Excel."""
    mensajes: list[str] = []
    for error in exc.errors():
        mensaje = traducir_error_validacion(error)
        ubicacion = [parte for parte in error.get("loc", ()) if isinstance(parte, str)]
        if ubicacion:
            campo = ubicacion[-1]
            mensaje = f"{etiquetas.get(campo, campo)}: {mensaje}"
        if mensaje not in mensajes:
            mensajes.append(mensaje)
    return mensajes or ["Los datos no son válidos."]


def resolver_cargo(nombre: str, contexto: Contexto, resultado: ResultadoFila) -> int | None:
    """Busca el cargo en el catálogo; nunca lo crea."""
    buscado = clave(nombre)
    encontrado = contexto.cargos.compatibles.get(buscado)
    if encontrado:
        resultado.cargo = encontrado[1]
        return encontrado[0]

    otro = contexto.cargos.otros.get(buscado)
    if otro:
        ambito = "los cuadros" if contexto.tipo is TipoImportacion.asp else "los ASP"
        resultado.error(
            f"El cargo «{otro[1]}» existe pero no está habilitado para "
            f"{'ASP' if contexto.tipo is TipoImportacion.asp else 'cuadros'} "
            f"(está limitado a {ambito})."
        )
        return None

    resultado.error(
        f"El cargo «{nombre}» no existe en el catálogo. Créalo primero en "
        "Cargos y vuelve a importar."
    )
    return None
