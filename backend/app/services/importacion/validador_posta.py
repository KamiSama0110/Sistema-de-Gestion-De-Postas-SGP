"""Validación de una fila de la plantilla de postas.

El nombre de la posta es único. Si ya existe, la importación no la actualiza:
el archivo podría traer datos viejos y pisar una posta que se editó a mano.
"""

from pydantic import ValidationError

from app.schemas.importacion import PostaImportCreate, TipoImportacion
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
from app.services.importacion.normalizacion import a_tipo_posta, clave


ETIQUETAS = etiquetas(TipoImportacion.postas)

NOMBRE_TIPO = {
    "interior": "Interior",
    "perimetral": "Perimetral",
    "movil": "Móvil",
    "punto_critico": "Punto crítico",
}


class ValidadorPosta:
    tipo = TipoImportacion.postas

    def validar(self, fila: Fila, contexto: Contexto) -> ResultadoFila:
        valores = fila.valores
        resultado = ResultadoFila(fila=fila.numero, valores=valores_crudos(fila))

        nombre = texto_obligatorio(resultado, valores, "nombre", ETIQUETAS)
        resultado.nombre = nombre

        tipo_texto = texto_obligatorio(resultado, valores, "tipo", ETIQUETAS)
        tipo = convertir(resultado, a_tipo_posta, tipo_texto or "")
        activa = booleano(valores, "activa", True, resultado, ETIQUETAS)

        if nombre:
            resultado.clave_unica = clave(nombre)
            existente = contexto.postas.get(resultado.clave_unica)
            if existente:
                resultado.error(
                    f"Ya existe una posta con el nombre «{existente[1]}». "
                    "La importación solo crea postas nuevas; para cambiar sus datos "
                    "edítela en Postas."
                )

        resultado.detalle = {
            "Nombre": nombre or "",
            "Tipo": NOMBRE_TIPO.get(tipo.value, tipo.value) if tipo else "",
            "Activa": "Sí" if activa else "No",
        }

        if resultado.motivos:
            return resultado

        try:
            resultado.datos = PostaImportCreate(
                nombre=nombre,
                tipo=tipo,
                descripcion=texto_opcional(valores, "descripcion"),
                ubicacion=texto_opcional(valores, "ubicacion"),
                observaciones=texto_opcional(valores, "observaciones"),
                activa=activa,
            )
        except ValidationError as exc:
            for mensaje in mensajes_validacion(exc, ETIQUETAS):
                resultado.error(mensaje)

        return resultado
