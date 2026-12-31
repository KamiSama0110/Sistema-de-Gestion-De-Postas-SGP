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

CAMPOS_CARGO: tuple[Campo, ...] = (
    Campo("nombre", "Nombre", ("nombre", "cargo", "puesto"), True),
    Campo("descripcion", "Descripción", ("descripcion", "descripción", "detalle"), False),
    Campo("ambito", "Ámbito", ("ambito", "ámbito", "alcance", "aplica a"), False),
    Campo("activo", "Activo", ("activo", "estado", "situacion", "situación"), False),
)

CAMPOS_POSTA: tuple[Campo, ...] = (
    Campo("nombre", "Nombre", ("nombre", "posta", "nombre de la posta"), True),
    Campo("tipo", "Tipo", ("tipo", "tipo de posta"), True),
    Campo("ubicacion", "Ubicación", ("ubicacion", "ubicación", "lugar", "direccion", "dirección"), False),
    Campo("descripcion", "Descripción", ("descripcion", "descripción", "detalle"), False),
    Campo("observaciones", "Observaciones", ("observaciones", "notas", "obs"), False),
    Campo("activa", "Activa", ("activa", "activo", "estado", "situacion", "situación"), False),
)

CAMPOS_TURNO: tuple[Campo, ...] = (
    Campo("posta", "Posta", ("posta", "nombre de la posta"), True),
    Campo("nombre", "Turno", ("turno", "nombre", "nombre del turno"), True),
    Campo("hora_inicio", "Hora de inicio", ("hora de inicio", "hora inicio", "inicio", "desde"), True),
    Campo("hora_fin", "Hora de fin", ("hora de fin", "hora fin", "fin", "hasta"), True),
    Campo("asp_requeridos", "ASP requeridos", ("asp requeridos", "asp", "cantidad de asp", "plazas"), False),
    Campo("activo", "Activo", ("activo", "estado", "situacion", "situación"), False),
)


CAMPOS_POR_TIPO: dict[TipoImportacion, tuple[Campo, ...]] = {
    TipoImportacion.asp: CAMPOS_ASP,
    TipoImportacion.cuadros: CAMPOS_CUADRO,
    TipoImportacion.cargos: CAMPOS_CARGO,
    TipoImportacion.postas: CAMPOS_POSTA,
    TipoImportacion.turnos: CAMPOS_TURNO,
}


def campos_de(tipo: TipoImportacion) -> tuple[Campo, ...]:
    return CAMPOS_POR_TIPO[tipo]


def etiquetas(tipo: TipoImportacion) -> dict[str, str]:
    return {campo.nombre: campo.etiqueta for campo in campos_de(tipo)}
