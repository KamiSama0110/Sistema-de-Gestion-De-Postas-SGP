"""Validación de una fila de la plantilla de cuadros."""

from pydantic import ValidationError

from app.schemas.importacion import CuadroImportCreate, TipoImportacion
from app.services.importacion.base import (
    Contexto,
    ResultadoFila,
    booleano,
    mensajes_validacion,
    resolver_cargo,
    valores_crudos,
)
from app.services.importacion.campos import etiquetas
from app.services.importacion.lector import Fila, a_ci, a_texto
from app.services.importacion.normalizacion import a_sexo


ETIQUETAS = etiquetas(TipoImportacion.cuadros)


def _detalle(resultado: ResultadoFila, area: str | None) -> dict[str, str]:
    return {
        "CI": resultado.ci or "",
        "Nombre": " ".join(p for p in (resultado.nombre, resultado.apellidos) if p),
        "Cargo": resultado.cargo or "",
        "Área": area or "",
    }


class ValidadorCuadro:
    tipo = TipoImportacion.cuadros

    def validar(self, fila: Fila, contexto: Contexto) -> ResultadoFila:
        valores = fila.valores
        resultado = ResultadoFila(fila=fila.numero, valores=valores_crudos(fila))

        resultado.ci = a_texto(valores.get("ci"))
        resultado.nombre = a_texto(valores.get("nombre"))
        resultado.apellidos = a_texto(valores.get("apellidos"))
        resultado.cargo = a_texto(valores.get("cargo"))

        ci = None
        try:
            ci = a_ci(valores.get("ci"))
            resultado.ci = ci
        except ValueError as exc:
            resultado.error(str(exc))

        nombre = a_texto(valores.get("nombre"))
        if not nombre:
            resultado.error("Falta el campo Nombre.")
        apellidos = a_texto(valores.get("apellidos"))
        if not apellidos:
            resultado.error("Falta el campo Apellidos.")

        area = a_texto(valores.get("area"))
        if not area:
            resultado.error("Falta el campo Área.")

        sexo = None
        try:
            sexo = a_sexo(a_texto(valores.get("sexo")) or "")
        except ValueError as exc:
            resultado.error(str(exc))

        cargo_texto = a_texto(valores.get("cargo"))
        cargo_id = None
        if not cargo_texto:
            resultado.error("Falta el campo Cargo.")
        else:
            cargo_id = resolver_cargo(cargo_texto, contexto, resultado)

        activo = booleano(valores, "activo", True, resultado, ETIQUETAS)
        sin_guardia = booleano(valores, "sin_guardia_vie_dom", False, resultado, ETIQUETAS)

        if ci:
            dueno = contexto.ci_existentes.get(ci)
            if dueno:
                resultado.error(f"El CI {ci} ya está registrado ({dueno}).")

        resultado.detalle = _detalle(resultado, area)
        if resultado.motivos:
            return resultado

        try:
            resultado.datos = CuadroImportCreate(
                nombre=nombre,
                apellidos=apellidos,
                ci=ci,
                cargo_id=cargo_id,
                area=area,
                telefono=a_texto(valores.get("telefono")),
                sexo=sexo,
                sin_guardia_vie_dom=sin_guardia,
                observaciones=a_texto(valores.get("observaciones")),
                activo=activo,
            )
        except ValidationError as exc:
            for mensaje in mensajes_validacion(exc, ETIQUETAS):
                resultado.error(mensaje)

        return resultado
