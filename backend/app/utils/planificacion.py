"""Motor genérico de asignación de guardias.

No conoce el dominio (cuadros, franjas, ASP). Recibe slots y candidatos ya
preparados y aplica: orden por historial, espaciado uniforme y prioridad/bloqueo.
Los adaptadores de dominio se encargan de cargar datos y traducir reglas.
"""

from __future__ import annotations

import math
import random
from datetime import date
from typing import Any, Callable


def seleccionar_espaciados(items: list[dict], cantidad: int) -> list[dict]:
    """Selecciona `cantidad` items con espaciado uniforme sobre la lista."""
    n = len(items)
    if cantidad >= n:
        return list(items)
    if cantidad <= 0:
        return []
    indices = sorted({math.floor((i + 0.5) * n / cantidad) for i in range(cantidad)})
    return [items[i] for i in indices]


def ordenar_por_historial(
    candidatos: list[dict],
    *,
    id_key: str,
    historial: dict[Any, date | None],
    semilla: int | None = None,
) -> list[dict]:
    """Primero quien no tiene historial o lleva más tiempo sin asignación."""
    orden = sorted(candidatos, key=lambda c: c[id_key])
    if semilla is not None:
        random.Random(semilla).shuffle(orden)
    orden.sort(
        key=lambda c: (
            0 if historial.get(c[id_key]) is None else 1,
            historial.get(c[id_key]) or date.min,
        )
    )
    return orden


def asignar_por_grupo(
    slots: list[dict],
    candidatos: list[dict],
    *,
    id_key: str,
    grupo_slot: str,
    compatible: Callable[[dict, dict], bool],
    prioridad_slot: Callable[[dict], bool],
    bloqueado: Callable[[dict, dict], bool] | None = None,
    historial: dict[Any, date | None] | None = None,
    semilla: int | None = None,
) -> tuple[list[dict], list[Any]]:
    """Asigna candidatos a slots por grupo.

    - Agrupa slots por `grupo_slot`.
    - Filtra candidatos compatibles usando el slot representativo del grupo.
    - Selecciona slots con espaciado uniforme según candidatos disponibles.
    - Asigna primero slots prioritarios y luego el resto, respetando `bloqueado`.
    - Devuelve (asignaciones, grupos_sin_candidatos).
    """
    historial = historial or {}
    asignaciones: list[dict] = []
    grupos_sin_candidatos: list[Any] = []

    for grupo in sorted({s[grupo_slot] for s in slots}):
        slots_grupo = sorted((s for s in slots if s[grupo_slot] == grupo), key=lambda s: s["fecha"])
        representativo = slots_grupo[0]
        compatibles = ordenar_por_historial(
            [c for c in candidatos if compatible(c, representativo)],
            id_key=id_key,
            historial=historial,
            semilla=semilla,
        )
        if not compatibles:
            grupos_sin_candidatos.append(grupo)
            continue

        seleccionados = seleccionar_espaciados(slots_grupo, len(compatibles))
        prioritarios = [s for s in seleccionados if prioridad_slot(s)]
        normales = [s for s in seleccionados if not prioridad_slot(s)]

        disponibles = list(compatibles)
        for slot in prioritarios + normales:
            idx = None
            for i, candidato in enumerate(disponibles):
                if bloqueado and bloqueado(candidato, slot):
                    continue
                idx = i
                break
            if idx is None:
                continue
            elegido = disponibles.pop(idx)
            asignaciones.append({id_key: elegido[id_key], "fecha": slot["fecha"], grupo_slot: grupo})

    return asignaciones, grupos_sin_candidatos
