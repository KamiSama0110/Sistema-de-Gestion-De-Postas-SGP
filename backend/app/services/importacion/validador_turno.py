"""Validación de una fila de la plantilla de turnos.

Cada fila es un turno de una posta que ya existe. La posta se busca por
nombre y nunca se crea desde aquí: un nombre mal escrito no debe inventar una
posta nueva. `cruza_medianoche` no se importa; se calcula igual que en el alta
manual.
"""

from pydantic import ValidationError

from app.schemas.importacion import TipoImportacion, TurnoImportCreate
from app.services.importacion.base import (
    Contexto,
    ResultadoFila,
    booleano,
    convertir,
    mensajes_validacion,
    texto_obligatorio,
    valores_crudos,
)
from app.services.importacion.campos import etiquetas
from app.services.importacion.lector import Fila, a_entero, a_hora
from app.services.importacion.normalizacion import clave


ETIQUETAS = etiquetas(TipoImportacion.turnos)


def _hhmm(valor) -> str:
    return f"{valor.hour:02d}:{valor.minute:02d}"


class ValidadorTurno:
    tipo = TipoImportacion.turnos

    def validar(self, fila: Fila, contexto: Contexto) -> ResultadoFila:
        valores = fila.valores
        resultado = ResultadoFila(fila=fila.numero, valores=valores_crudos(fila))

        posta_texto = texto_obligatorio(resultado, valores, "posta", ETIQUETAS)
        nombre = texto_obligatorio(resultado, valores, "nombre", ETIQUETAS)
        resultado.nombre = nombre

        hora_inicio = convertir(
            resultado, a_hora, valores.get("hora_inicio"), ETIQUETAS["hora_inicio"]
        )
        hora_fin = convertir(
            resultado, a_hora, valores.get("hora_fin"), ETIQUETAS["hora_fin"]
        )

        crudo_asp = valores.get("asp_requeridos")
        if crudo_asp is None or (isinstance(crudo_asp, str) and not crudo_asp.strip()):
            asp_requeridos = 1
        else:
            asp_requeridos = convertir(
                resultado, a_entero, crudo_asp, ETIQUETAS["asp_requeridos"]
            )

        activo = booleano(valores, "activo", True, resultado, ETIQUETAS)

        posta_id = None
        posta_nombre = ""
        if posta_texto:
            posta = contexto.postas.get(clave(posta_texto))
            if posta is None:
                resultado.error(
                    f"La posta «{posta_texto}» no existe. Créela primero en Postas "
                    "y vuelve a importar los turnos."
                )
            else:
                posta_id, posta_nombre, posta_activa = posta
                if not posta_activa:
                    resultado.error(
                        f"La posta «{posta_nombre}» está inactiva; actívela antes "
                        "de agregarle turnos."
                    )

        horario = ""
        if hora_inicio and hora_fin:
            horario = f"{_hhmm(hora_inicio)}-{_hhmm(hora_fin)}"

        if posta_id is not None and nombre:
            horario_clave = f"{_hhmm(hora_inicio)}-{_hhmm(hora_fin)}" if horario else ""
            resultado.clave_unica = f"{posta_id}|{clave(nombre)}|{horario_clave}"
            if horario:
                existente = (posta_id, clave(nombre), _hhmm(hora_inicio), _hhmm(hora_fin))
                if existente in contexto.turnos_existentes:
                    resultado.error(
                        f"Ya existe un turno «{nombre}» de {_hhmm(hora_inicio)} a "
                        f"{_hhmm(hora_fin)} en la posta «{posta_nombre}»."
                    )
                elif any(
                    turno[0] == posta_id
                    and turno[1] == clave(nombre)
                    for turno in contexto.turnos_existentes
                ):
                    resultado.aviso(
                        f"La posta «{posta_nombre}» ya tiene un turno llamado "
                        f"«{nombre}» con otro horario; verifique que no sea un "
                        "duplicado."
                    )

        resultado.detalle = {
            "Posta": posta_nombre or posta_texto or "",
            "Turno": nombre or "",
            "Horario": horario,
            "ASP": str(asp_requeridos) if asp_requeridos is not None else "",
        }

        if resultado.motivos:
            return resultado

        try:
            resultado.datos = TurnoImportCreate(
                posta_id=posta_id,
                nombre=nombre,
                hora_inicio=hora_inicio,
                hora_fin=hora_fin,
                asp_requeridos=asp_requeridos,
                activo=activo,
            )
        except ValidationError as exc:
            for mensaje in mensajes_validacion(exc, ETIQUETAS):
                resultado.error(mensaje)

        return resultado
