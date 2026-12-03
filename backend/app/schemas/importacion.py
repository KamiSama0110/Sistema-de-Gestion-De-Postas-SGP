"""Schemas de la importación desde Excel.

`ASPImportCreate` y `CuadroImportCreate` heredan de los schemas de creación
existentes para reutilizar todas sus reglas (CI cubano, edades, teléfono,
longitudes). Solo agregan lo que la creación manual no necesita: el estado
inicial del ASP y la obligación de traer el cargo ya resuelto a id.
"""

import enum
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

from app.core.types import Id
from app.models.enums import EstadoASPEnum
from app.schemas.asp import ASPBase
from app.schemas.cuadro import CuadroBase


class TipoImportacion(str, enum.Enum):
    asp = "asp"
    cuadros = "cuadros"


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
    motivos: list[str] = Field(default_factory=list)
    avisos: list[str] = Field(default_factory=list)
    # Valores originales de la fila (solo en las filas con error), para
    # reconstruir el Excel de errores sin volver a leer el archivo.
    valores: dict[str, str] = Field(default_factory=dict)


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
