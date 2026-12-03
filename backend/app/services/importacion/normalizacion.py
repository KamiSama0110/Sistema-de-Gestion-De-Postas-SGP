"""Normalización de los valores que llegan del Excel.

Todo se compara sin acentos, sin mayúsculas y con los espacios colapsados,
porque el archivo lo escribe una persona y "Técnico Medio", "tecnico medio" y
"TECNICO  MEDIO" son el mismo valor.
"""

import re
import unicodedata

from app.models.enums import (
    AmbitoCargoEnum,
    EscolaridadEnum,
    EstadoASPEnum,
    SexoEnum,
    TipoPostaEnum,
)


def sin_acentos(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


def clave(valor: str) -> str:
    """Forma canónica para comparar textos: sin acentos, minúsculas, un espacio."""
    limpio = sin_acentos(str(valor)).replace("\u00a0", " ")
    return re.sub(r"\s+", " ", limpio).strip().lower()


_SEXO = {
    "m": SexoEnum.masculino,
    "masculino": SexoEnum.masculino,
    "hombre": SexoEnum.masculino,
    "varon": SexoEnum.masculino,
    "caballero": SexoEnum.masculino,
    "f": SexoEnum.femenino,
    "femenino": SexoEnum.femenino,
    "mujer": SexoEnum.femenino,
    "hembra": SexoEnum.femenino,
}

_ESCOLARIDAD = {
    "primaria": EscolaridadEnum.primaria,
    "primario": EscolaridadEnum.primaria,
    "secundaria": EscolaridadEnum.secundaria,
    "secundario": EscolaridadEnum.secundaria,
    "preuniversitario": EscolaridadEnum.preuniversitario,
    "pre": EscolaridadEnum.preuniversitario,
    "tecnico medio": EscolaridadEnum.tecnico_medio,
    "tecnico_medio": EscolaridadEnum.tecnico_medio,
    "tecnico": EscolaridadEnum.tecnico_medio,
    "universitario": EscolaridadEnum.universitario,
    "universidad": EscolaridadEnum.universitario,
    "superior": EscolaridadEnum.universitario,
}

_ESTADO = {
    "activo": EstadoASPEnum.activo,
    "suspendido": EstadoASPEnum.suspendido,
    "baja temporal": EstadoASPEnum.baja_temporal,
    "baja_temporal": EstadoASPEnum.baja_temporal,
    "baja definitiva": EstadoASPEnum.baja_definitiva,
    "baja_definitiva": EstadoASPEnum.baja_definitiva,
}

_AMBITO = {
    "asp": AmbitoCargoEnum.asp,
    "cuadro": AmbitoCargoEnum.cuadro,
    "cuadros": AmbitoCargoEnum.cuadro,
    "ambos": AmbitoCargoEnum.ambos,
    "todos": AmbitoCargoEnum.ambos,
    "ambas": AmbitoCargoEnum.ambos,
    "asp y cuadros": AmbitoCargoEnum.ambos,
    "asp y cuadro": AmbitoCargoEnum.ambos,
}

_TIPO_POSTA = {
    "interior": TipoPostaEnum.interior,
    "interiores": TipoPostaEnum.interior,
    "perimetral": TipoPostaEnum.perimetral,
    "perimetro": TipoPostaEnum.perimetral,
    "perimetrica": TipoPostaEnum.perimetral,
    "movil": TipoPostaEnum.movil,
    "moviles": TipoPostaEnum.movil,
    "punto critico": TipoPostaEnum.punto_critico,
    "puntos criticos": TipoPostaEnum.punto_critico,
    "critico": TipoPostaEnum.punto_critico,
    "punto_critico": TipoPostaEnum.punto_critico,
}

_BOOLEANOS = {
    "si": True, "sí": True, "s": True, "1": True, "x": True,
    "true": True, "verdadero": True, "v": True,
    "no": False, "n": False, "0": False, "false": False, "falso": False,
    "f": False,
}


def a_sexo(valor: str) -> SexoEnum:
    resultado = _SEXO.get(clave(valor))
    if resultado is None:
        raise ValueError("El sexo debe ser Masculino o Femenino.")
    return resultado


def a_escolaridad(valor: str) -> EscolaridadEnum:
    resultado = _ESCOLARIDAD.get(clave(valor))
    if resultado is None:
        raise ValueError(
            "La escolaridad debe ser Primaria, Secundaria, Preuniversitario, "
            "Técnico Medio o Universitario."
        )
    return resultado


def a_estado(valor: str) -> EstadoASPEnum:
    resultado = _ESTADO.get(clave(valor))
    if resultado is None:
        raise ValueError(
            "El estado debe ser Activo, Suspendido, Baja temporal o Baja definitiva."
        )
    return resultado


def a_ambito(valor: str) -> AmbitoCargoEnum:
    resultado = _AMBITO.get(clave(valor))
    if resultado is None:
        raise ValueError("El ámbito debe ser ASP, Cuadro o Ambos.")
    return resultado


def a_tipo_posta(valor: str) -> TipoPostaEnum:
    resultado = _TIPO_POSTA.get(clave(valor))
    if resultado is None:
        raise ValueError(
            "El tipo de posta debe ser Interior, Perimetral, Móvil o Punto crítico."
        )
    return resultado


def a_booleano(valor) -> bool | None:
    """Devuelve None si el valor no es reconocible, para que el llamador decida."""
    if isinstance(valor, bool):
        return valor
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        if valor == 1:
            return True
        if valor == 0:
            return False
        return None
    if isinstance(valor, str):
        return _BOOLEANOS.get(clave(valor))
    return None
