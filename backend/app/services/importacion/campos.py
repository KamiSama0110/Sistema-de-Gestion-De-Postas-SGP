"""Definición de columnas de cada plantilla.

El orden de `CAMPOS_*` es el orden de la plantilla y del Excel de errores.
Los alias se comparan ya normalizados (sin acentos, minúsculas y con los
espacios colapsados), así que aquí se escriben en su forma natural.
"""

from dataclasses import dataclass

from app.schemas.importacion import TipoImportacion


@dataclass(frozen=True)
class Campo:
    nombre: str
    etiqueta: str
    alias: tuple[str, ...] = ()
    obligatorio: bool = False


CAMPOS_ASP: tuple[Campo, ...] = (
    Campo("ci", "CI", ("ci", "carnet", "carné", "carné de identidad", "cédula", "cedula"), True),
    Campo("nombre", "Nombre", ("nombre", "nombres"), True),
    Campo("apellidos", "Apellidos", ("apellidos", "apellido"), True),
    Campo("fecha_nacimiento", "Fecha de nacimiento", ("fecha de nacimiento", "fecha nacimiento", "nacimiento"), True),
    Campo("sexo", "Sexo", ("sexo", "genero", "género"), True),
    Campo("nivel_escolaridad", "Escolaridad", ("escolaridad", "nivel escolar", "nivel de escolaridad", "nivel educacional"), True),
    Campo("cargo", "Cargo", ("cargo", "puesto"), True),
    Campo("fecha_ingreso", "Fecha de ingreso", ("fecha de ingreso", "fecha ingreso", "ingreso"), True),
    Campo("estado", "Estado", ("estado", "situacion", "situación"), False),
    Campo("telefono", "Teléfono", ("telefono", "teléfono", "celular", "movil", "móvil", "tel"), False),
    Campo("direccion", "Dirección", ("direccion", "dirección", "domicilio"), False),
    Campo("observaciones", "Observaciones", ("observaciones", "notas", "obs"), False),
)

CAMPOS_CUADRO: tuple[Campo, ...] = (
    Campo("ci", "CI", ("ci", "carnet", "carné", "carné de identidad", "cédula", "cedula"), True),
    Campo("nombre", "Nombre", ("nombre", "nombres"), True),
    Campo("apellidos", "Apellidos", ("apellidos", "apellido"), True),
    Campo("sexo", "Sexo", ("sexo", "genero", "género"), True),
    Campo("cargo", "Cargo", ("cargo", "puesto"), True),
    Campo("area", "Área", ("area", "área", "departamento"), True),
    Campo("telefono", "Teléfono", ("telefono", "teléfono", "celular", "movil", "móvil", "tel"), False),
    Campo("sin_guardia_vie_dom", "Sin guardia vie-dom", ("sin guardia vie-dom", "sin guardia viernes domingo", "sin guardia fin de semana"), False),
    Campo("activo", "Activo", ("activo", "estado", "situacion", "situación"), False),
    Campo("observaciones", "Observaciones", ("observaciones", "notas", "obs"), False),
)


def campos_de(tipo: TipoImportacion) -> tuple[Campo, ...]:
    return CAMPOS_ASP if tipo is TipoImportacion.asp else CAMPOS_CUADRO


def etiquetas(tipo: TipoImportacion) -> dict[str, str]:
    return {campo.nombre: campo.etiqueta for campo in campos_de(tipo)}
