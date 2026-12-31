"""Validación de una fila de la plantilla de cargos.

El nombre del cargo es único en todo el catálogo (la base de datos lo exige
con un índice sobre `lower(nombre)`), así que un nombre repetido es siempre un
error: nunca se actualiza ni se mezcla con el cargo existente.
"""

from pydantic import ValidationError

from app.models.enums import AmbitoCargoEnum
from app.schemas.importacion import CargoImportCreate, TipoImportacion
from app.services.importacion.base import (
    Contexto,
    ResultadoFila,
    booleano,
    convertir,
    mensajes_validacion,
    texto_obligatorio,
    texto_opcional,
    valores_crudos,
)
from app.services.importacion.campos import etiquetas
from app.services.importacion.lector import Fila
from app.services.importacion.normalizacion import a_ambito, clave


ETIQUETAS = etiquetas(TipoImportacion.cargos)

NOMBRE_AMBITO = {
    AmbitoCargoEnum.asp.value: "ASP",
    AmbitoCargoEnum.cuadro.value: "Cuadro",
    AmbitoCargoEnum.ambos.value: "Ambos",
}


class ValidadorCargo:
    tipo = TipoImportacion.cargos

    def validar(self, fila: Fila, contexto: Contexto) -> ResultadoFila:
        valores = fila.valores
        resultado = ResultadoFila(fila=fila.numero, valores=valores_crudos(fila))

        nombre = texto_obligatorio(resultado, valores, "nombre", ETIQUETAS)
        resultado.nombre = nombre

        ambito_texto = texto_opcional(valores, "ambito")
        if ambito_texto:
            ambito = convertir(resultado, a_ambito, ambito_texto)
        else:
            # Un cargo sin ámbito es útil para ASP y para cuadros.
            ambito = AmbitoCargoEnum.ambos

        activo = booleano(valores, "activo", True, resultado, ETIQUETAS)

        if nombre:
            resultado.clave_unica = clave(nombre)
            existente = contexto.cargos_existentes.get(resultado.clave_unica)
            if existente:
                nombre_oficial, ambito_actual = existente
                resultado.error(
                    f"Ya existe el cargo «{nombre_oficial}» con ámbito "
                    f"{NOMBRE_AMBITO.get(ambito_actual, ambito_actual)}. "
                    "Si lo necesita en otro ámbito, cámbiele el ámbito en Cargos; "
                    "no se crea un duplicado."
                )

        resultado.cargo = nombre
        resultado.detalle = {
            "Nombre": nombre or "",
            "Ámbito": NOMBRE_AMBITO.get(ambito.value, ambito.value) if ambito else "",
            "Activo": "Sí" if activo else "No",
        }

        if resultado.motivos:
            return resultado

        try:
            resultado.datos = CargoImportCreate(
                nombre=nombre,
                descripcion=texto_opcional(valores, "descripcion"),
                ambito=ambito,
                activo=activo,
            )
        except ValidationError as exc:
            for mensaje in mensajes_validacion(exc, ETIQUETAS):
                resultado.error(mensaje)

        return resultado
