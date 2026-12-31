"""Validación de una fila de la plantilla de ASP."""

from pydantic import ValidationError

from app.models.enums import EstadoASPEnum
from app.schemas.importacion import ASPImportCreate, TipoImportacion
from app.services.importacion.base import (
    Contexto,
    ResultadoFila,
    clave_nombre,
    convertir,
    mensajes_validacion,
    resolver_cargo,
    texto_obligatorio,
    valores_crudos,
)
from app.services.importacion.campos import etiquetas
from app.services.importacion.lector import Fila, a_ci, a_fecha, a_texto
from app.services.importacion.normalizacion import a_escolaridad, a_estado, a_sexo


ETIQUETAS = etiquetas(TipoImportacion.asp)


def _detalle(resultado: ResultadoFila) -> dict[str, str]:
    return {
        "CI": resultado.ci or "",
        "Nombre": " ".join(p for p in (resultado.nombre, resultado.apellidos) if p),
        "Cargo": resultado.cargo or "",
    }


class ValidadorASP:
    tipo = TipoImportacion.asp

    def validar(self, fila: Fila, contexto: Contexto) -> ResultadoFila:
        valores = fila.valores
        resultado = ResultadoFila(fila=fila.numero, valores=valores_crudos(fila))

        resultado.ci = a_texto(valores.get("ci"))
        resultado.nombre = a_texto(valores.get("nombre"))
        resultado.apellidos = a_texto(valores.get("apellidos"))
        resultado.cargo = a_texto(valores.get("cargo"))

        ci = convertir(resultado, a_ci, valores.get("ci"))
        if ci:
            resultado.ci = ci

        nombre = texto_obligatorio(resultado, valores, "nombre", ETIQUETAS)
        apellidos = texto_obligatorio(resultado, valores, "apellidos", ETIQUETAS)

        fecha_nacimiento = convertir(
            resultado,
            a_fecha,
            valores.get("fecha_nacimiento"),
            ETIQUETAS["fecha_nacimiento"],
        )
        fecha_ingreso = convertir(
            resultado,
            a_fecha,
            valores.get("fecha_ingreso"),
            ETIQUETAS["fecha_ingreso"],
        )

        sexo = convertir(resultado, a_sexo, a_texto(valores.get("sexo")) or "")
        escolaridad = convertir(
            resultado, a_escolaridad, a_texto(valores.get("nivel_escolaridad")) or ""
        )

        estado_texto = a_texto(valores.get("estado"))
        if estado_texto:
            estado = convertir(resultado, a_estado, estado_texto)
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

        resultado.detalle = _detalle(resultado)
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
