"""Validación de una fila de la plantilla de ASP."""

from pydantic import ValidationError

from app.models.enums import EstadoASPEnum
from app.schemas.importacion import ASPImportCreate, TipoImportacion
from app.services.importacion.base import (
    Contexto,
    ResultadoFila,
    clave_nombre,
    mensajes_validacion,
    resolver_cargo,
    valores_crudos,
)
from app.services.importacion.campos import etiquetas
from app.services.importacion.lector import Fila, a_ci, a_fecha, a_texto
from app.services.importacion.normalizacion import a_escolaridad, a_estado, a_sexo


ETIQUETAS = etiquetas(TipoImportacion.asp)


def _convertir(resultado: ResultadoFila, funcion, valor, *args):
    try:
        return funcion(valor, *args)
    except ValueError as exc:
        resultado.error(str(exc))
        return None


def _texto_obligatorio(resultado: ResultadoFila, valores: dict, campo: str):
    texto = a_texto(valores.get(campo))
    if not texto:
        resultado.error(f"Falta el campo {ETIQUETAS[campo]}.")
    return texto


class ValidadorASP:
    tipo = TipoImportacion.asp

    def validar(self, fila: Fila, contexto: Contexto) -> ResultadoFila:
        valores = fila.valores
        resultado = ResultadoFila(fila=fila.numero, valores=valores_crudos(fila))

        resultado.ci = a_texto(valores.get("ci"))
        resultado.nombre = a_texto(valores.get("nombre"))
        resultado.apellidos = a_texto(valores.get("apellidos"))
        resultado.cargo = a_texto(valores.get("cargo"))

        ci = _convertir(resultado, a_ci, valores.get("ci"))
        if ci:
            resultado.ci = ci

        nombre = _texto_obligatorio(resultado, valores, "nombre")
        apellidos = _texto_obligatorio(resultado, valores, "apellidos")

        fecha_nacimiento = _convertir(
            resultado,
            a_fecha,
            valores.get("fecha_nacimiento"),
            ETIQUETAS["fecha_nacimiento"],
        )
        fecha_ingreso = _convertir(
            resultado,
            a_fecha,
            valores.get("fecha_ingreso"),
            ETIQUETAS["fecha_ingreso"],
        )

        sexo = _convertir(resultado, a_sexo, a_texto(valores.get("sexo")) or "")
        escolaridad = _convertir(
            resultado, a_escolaridad, a_texto(valores.get("nivel_escolaridad")) or ""
        )

        estado_texto = a_texto(valores.get("estado"))
        if estado_texto:
            estado = _convertir(resultado, a_estado, estado_texto)
        else:
            estado = EstadoASPEnum.activo

        cargo_texto = a_texto(valores.get("cargo"))
        cargo_id = None
        if not cargo_texto:
            resultado.error("Falta el campo Cargo.")
        else:
            cargo_id = resolver_cargo(cargo_texto, contexto, resultado)

        if ci:
            dueno = contexto.ci_existentes.get(ci)
            if dueno:
                resultado.error(f"El CI {ci} ya está registrado ({dueno}).")
            elif nombre and apellidos and clave_nombre(nombre, apellidos) in contexto.nombres_existentes:
                resultado.aviso(
                    "Ya existe un ASP con el mismo nombre y apellidos; "
                    "verifique que no sea un duplicado."
                )

        if resultado.motivos:
            return resultado

        try:
            resultado.datos = ASPImportCreate(
                ci=ci,
                nombre=nombre,
                apellidos=apellidos,
                fecha_nacimiento=fecha_nacimiento,
                sexo=sexo,
                nivel_escolaridad=escolaridad,
                telefono=a_texto(valores.get("telefono")),
                direccion=a_texto(valores.get("direccion")),
                fecha_ingreso=fecha_ingreso,
                cargo_id=cargo_id,
                observaciones=a_texto(valores.get("observaciones")),
                estado=estado,
            )
        except ValidationError as exc:
            for mensaje in mensajes_validacion(exc, ETIQUETAS):
                resultado.error(mensaje)

        return resultado
