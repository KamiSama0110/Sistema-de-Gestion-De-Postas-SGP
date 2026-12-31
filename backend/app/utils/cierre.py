"""Regla común para detectar guardias "sin cerrar".

Una guardia está sin cerrar cuando sigue planificada o activa y ya han pasado
más de ``MARGEN_CIERRE`` desde el fin real de su turno o franja. El margen
existe porque el administrador registra llegadas y salidas a posteriori; sin
él, el aviso saltaría todos los días con guardias que no tienen problemas.

La misma regla se usa en el dashboard (contadores y alertas) y en los filtros
``sin_cerrar`` de los listados, para que ambos muestren exactamente las mismas
guardias.
"""

from datetime import datetime, timedelta

from sqlalchemy import and_, or_

from app.models.cuadro import FranjaCuadro
from app.models.enums import (
    EstadoGuardiaCuadroEnum,
    EstadoGuardiaEnum,
    EstadoPlanGuardiaEnum,
)
from app.models.guardia import Guardia
from app.models.plan_guardia_cuadro import GuardiaCuadro, PlanGuardiaCuadro
from app.models.posta import TurnoPosta

MARGEN_CIERRE = timedelta(hours=24)

ESTADOS_ABIERTOS_ASP = (EstadoGuardiaEnum.planificada, EstadoGuardiaEnum.activa)
ESTADOS_ABIERTOS_CUADRO = (
    EstadoGuardiaCuadroEnum.planificada,
    EstadoGuardiaCuadroEnum.activa,
)


def limite_cierre(ahora: datetime | None = None) -> datetime:
    """Instante a partir del cual una guardia ya terminada se considera sin cerrar."""
    return (ahora or datetime.now()) - MARGEN_CIERRE


def vencida(fin: datetime, ahora: datetime | None = None) -> bool:
    """True si el fin real del turno/franja quedó antes del límite de cierre."""
    return fin < limite_cierre(ahora)


def condicion_asp_sin_cerrar(ahora: datetime | None = None):
    """Condición SQL para ``Guardia`` (requiere ``JOIN`` con ``TurnoPosta``).

    El fin real del turno es ``fecha + hora_fin`` y, si el turno cruza la
    medianoche, ``fecha + 1 día + hora_fin``. Se compara por partes (fecha y
    hora) para no depender de aritmética de fechas del motor SQL.
    """
    limite = limite_cierre(ahora)
    dia, hora = limite.date(), limite.time()
    dia_previo = dia - timedelta(days=1)
    return and_(
        Guardia.estado.in_(ESTADOS_ABIERTOS_ASP),
        or_(
            and_(
                TurnoPosta.cruza_medianoche.is_(False),
                or_(
                    Guardia.fecha < dia,
                    and_(Guardia.fecha == dia, TurnoPosta.hora_fin < hora),
                ),
            ),
            and_(
                TurnoPosta.cruza_medianoche.is_(True),
                or_(
                    Guardia.fecha < dia_previo,
                    and_(Guardia.fecha == dia_previo, TurnoPosta.hora_fin < hora),
                ),
            ),
        ),
    )


def condicion_cuadro_sin_cerrar(ahora: datetime | None = None):
    """Condición SQL para ``GuardiaCuadro``.

    Requiere ``JOIN`` con ``FranjaCuadro`` y ``PlanGuardiaCuadro``. Solo cuenta
    planes aprobados, porque los borradores no son operativos. Las horas de
    franja se guardan como texto ``HH:MM``, así que la comparación de cadenas
    equivale a comparar horas. Una franja cruza la medianoche cuando su hora de
    fin es menor que la de inicio, igual que en ``_construir_intervalo_franja``.
    """
    limite = limite_cierre(ahora)
    dia, hora = limite.date(), limite.strftime("%H:%M")
    dia_previo = dia - timedelta(days=1)
    cruza = FranjaCuadro.hora_fin < FranjaCuadro.hora_inicio
    return and_(
        PlanGuardiaCuadro.estado == EstadoPlanGuardiaEnum.aprobado,
        GuardiaCuadro.estado.in_(ESTADOS_ABIERTOS_CUADRO),
        or_(
            and_(
                ~cruza,
                or_(
                    GuardiaCuadro.fecha < dia,
                    and_(GuardiaCuadro.fecha == dia, FranjaCuadro.hora_fin < hora),
                ),
            ),
            and_(
                cruza,
                or_(
                    GuardiaCuadro.fecha < dia_previo,
                    and_(GuardiaCuadro.fecha == dia_previo, FranjaCuadro.hora_fin < hora),
                ),
            ),
        ),
    )
