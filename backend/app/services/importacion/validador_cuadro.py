"""Validación de una fila de la plantilla de cuadros."""

from pydantic import ValidationError

from app.schemas.importacion import CuadroImportCreate, TipoImportacion
from app.services.importacion.base import (
    Contexto,
    ResultadoFila,
    mensajes_validacion,
    resolver_cargo,
    valores_crudos,
)
from app.services.importacion.campos import etiquetas
from app.services.importacion.lector import Fila, a_ci, a_texto
from app.services.importacion.normalizacion import a_booleano, a_sexo


ETIQUETAS = etiquetas(TipoImportacion.cuadros)


def _booleano(valores: dict, campo: str, por_defecto: bool, resultado: ResultadoFila) -> bool:
    crudo = valores.get(campo)
    if crudo is None or (isinstance(crudo, str) and not crudo.strip()):
        return por_defecto
    valor = a_booleano(crudo)
    if valor is None:
        resultado.error(f"El campo {ETIQUETAS[campo]} debe ser Sí o No.")
        return por_defecto
    return valor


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

        activo = _booleano(valores, "activo", True, resultado)
        sin_guardia = _booleano(valores, "sin_guardia_vie_dom", False, resultado)

        if ci:
            dueno = contexto.ci_existentes.get(ci)
            if dueno:
                resultado.error(f"El CI {ci} ya está registrado ({dueno}).")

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
