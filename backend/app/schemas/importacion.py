"""Schemas de la importación desde Excel.

Los schemas de importación heredan de los schemas de creación existentes
para reutilizar todas sus reglas (CI cubano, edades, teléfono, longitudes,
horarios). Solo agregan lo que la creación manual no necesita: el estado
inicial, el flag de activo y la obligación de traer el cargo y la posta ya
resueltos a id.
"""

import enum
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

from app.core.types import Id
from app.models.enums import EstadoASPEnum
from app.schemas.asp import ASPBase
from app.schemas.cargo import CargoBase
from app.schemas.cuadro import CuadroBase
from app.schemas.posta import PostaBase, TurnoPostaCreate


class TipoImportacion(str, enum.Enum):
    asp = "asp"
    cuadros = "cuadros"
    cargos = "cargos"
    postas = "postas"
    turnos = "turnos"


class ASPImportCreate(ASPBase):
    estado: EstadoASPEnum = EstadoASPEnum.activo


class CuadroImportCreate(CuadroBase):
    # En la importación el cargo siempre viene resuelto del catálogo.
    cargo_id: Id
    activo: bool = True

    @model_validator(mode="after")
    def exigir_cargo(self):
        if self.cargo_id is None:
            raise ValueError("Debe especificar el cargo")
        return self


class FilaPreview(BaseModel):
    fila: int
    ci: Optional[str] = None
    nombre: Optional[str] = None
    apellidos: Optional[str] = None
    cargo: Optional[str] = None
    estado: Literal["nueva", "error"]
    # Columnas visibles de la vista previa, ya formateadas según el tipo
    # (CI y nombre para ASP; horario para turnos; etc.).
    detalle: dict[str, str] = Field(default_factory=dict)
    motivos: list[str] = Field(default_factory=list)
    avisos: list[str] = Field(default_factory=list)
    # Valores originales de la fila (solo en las filas con error), para
    # reconstruir el Excel de errores sin volver a leer el archivo.
    valores: dict[str, str] = Field(default_factory=dict)


class CargoImportCreate(CargoBase):
    # El alta manual siempre crea el cargo activo; la importación puede venir
    # con cargos históricos ya desactivados.
    activo: bool = True


class PostaImportCreate(PostaBase):
    activa: bool = True


class TurnoImportCreate(TurnoPostaCreate):
    # La posta se resuelve del catálogo por nombre; nunca se crea aquí.
    posta_id: Id
    activo: bool = True


class PreviewResponse(BaseModel):
    tipo: TipoImportacion
    total_filas: int
    nuevas: int
    con_error: int
    archivo_ya_importado: bool = False
    filas: list[FilaPreview]


class ResumenImportacion(BaseModel):
    tipo: TipoImportacion
    total: int
    creados: int
    con_error: int
    filas_error: list[FilaPreview] = Field(default_factory=list)


class ErroresRequest(BaseModel):
    """Filas con error tal como las devolvió la validación."""

    filas: list[FilaPreview] = Field(..., min_length=1, max_length=2000)
