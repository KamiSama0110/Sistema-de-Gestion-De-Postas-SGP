from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.cuadro import Cuadro
from app.models.enums import EstadoGuardiaCuadroEnum, EstadoPlanGuardiaEnum
from app.models.plan_guardia_cuadro import GuardiaCuadro, PlanGuardiaCuadro
from app.schemas.plan import GenerarPlanRequest
from app.services.feriado_service import get_feriado_by_fecha
from app.services.franja_service import listar_franjas
from app.services.guardia_cuadro_service import (
    MAX_GUARDIAS_CUADRO_POR_MES,
    validar_asignacion,
)
from app.utils.planificacion import asignar_por_grupo

_DIAS_POR_MES = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def _dias_del_mes(anio: int, mes: int) -> list[date]:
    dia_max = _DIAS_POR_MES[mes - 1]
    if mes == 2 and (anio % 4 == 0 and (anio % 100 != 0 or anio % 400 == 0)):
        dia_max = 29
    return [date(anio, mes, dia) for dia in range(1, dia_max + 1)]


def generar_asignaciones(
    cuadros: list[dict],
    slots: list[dict],
    historial: dict[int, date | None],
    semilla: int | None = None,
) -> tuple[list[dict], list[str]]:
    """Adaptador de cuadros: traduce reglas de dominio al motor genérico."""
    if not slots:
        return [], []

    nombres_franja = {s["franja_id"]: s["franja_nombre"] for s in slots}
    sexo_franja = {s["franja_id"]: s["sexo_permitido"] for s in slots}

    asignaciones, grupos_sin_candidatos = asignar_por_grupo(
        slots,
        cuadros,
        id_key="cuadro_id",
        grupo_slot="franja_id",
        compatible=lambda c, s: c["sexo"] == s["sexo_permitido"],
        prioridad_slot=lambda s: s["es_finde"],
        bloqueado=lambda c, s: s["es_finde"] and c["sin_guardia_vie_dom"],
        historial=historial,
        semilla=semilla,
    )

    advertencias = []
    for franja_id in grupos_sin_candidatos:
        sexo = sexo_franja[franja_id]
        nombre = nombres_franja[franja_id]
        advertencias.append(
            f"No hay cuadros activos de sexo {sexo.value} disponibles para la franja {nombre}"
        )
    return asignaciones, advertencias


async def generar_plan(
    db: AsyncSession, plan: PlanGuardiaCuadro, datos: GenerarPlanRequest
) -> dict:
    
    if plan.estado != EstadoPlanGuardiaEnum.borrador:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Solo se puede generar un plan en estado borrador",
        )

    if datos.modo == "reemplazar":
        await db.execute(
            delete(GuardiaCuadro).where(
                GuardiaCuadro.plan_id == plan.id,
                GuardiaCuadro.estado == EstadoGuardiaCuadroEnum.planificada,
            )
        )
        await db.commit()

    franjas = [f for f in await listar_franjas(db) if f.activa]
    existentes = (
        await db.execute(
            select(GuardiaCuadro).where(GuardiaCuadro.plan_id == plan.id)
        )
    ).scalars().all()

   
    ocupadas_all: set[tuple[date, int]] = set()
    ocupadas_cubiertas: set[tuple[date, int]] = set()
    conteo_cuadro: dict[int, int] = {}
    for g in existentes:
        ocupadas_all.add((g.fecha, g.franja_id))
        if g.estado != EstadoGuardiaCuadroEnum.cancelada:
            ocupadas_cubiertas.add((g.fecha, g.franja_id))
            conteo_cuadro[g.cuadro_id] = conteo_cuadro.get(g.cuadro_id, 0) + 1

    slots_aplicables: list[dict] = []
    for fecha in _dias_del_mes(plan.anio, plan.mes):
        if await get_feriado_by_fecha(db, fecha):
            continue
        for franja in franjas:
            if fecha.weekday() not in franja.dias_semana:
                continue
            slots_aplicables.append(
                {
                    "fecha": fecha,
                    "franja_id": franja.id,
                    "franja_nombre": franja.nombre,
                    "sexo_permitido": franja.sexo_permitido,
                    "es_finde": fecha.weekday() >= 4,
                }
            )

    slots_libres = [
        s
        for s in slots_aplicables
        if (s["fecha"], s["franja_id"]) not in ocupadas_all
    ]

    cuadros_db = (
        await db.execute(select(Cuadro).where(Cuadro.activo.is_(True)))
    ).scalars().all()

    cuadros: list[dict] = []
    for c in cuadros_db:
        if conteo_cuadro.get(c.id, 0) >= MAX_GUARDIAS_CUADRO_POR_MES:
            continue
        cuadros.append(
            {
                "cuadro_id": c.id,
                "sexo": c.sexo,
                "sin_guardia_vie_dom": c.sin_guardia_vie_dom,
            }
        )

    historial = {
        fila[0]: fila[1]
        for fila in (
            await db.execute(
                select(GuardiaCuadro.cuadro_id, func.max(GuardiaCuadro.fecha))
                .join(
                    PlanGuardiaCuadro,
                    PlanGuardiaCuadro.id == GuardiaCuadro.plan_id,
                )
                .where(PlanGuardiaCuadro.estado == EstadoPlanGuardiaEnum.aprobado)
                .group_by(GuardiaCuadro.cuadro_id)
            )
        ).all()
    }

    asignaciones, advertencias_asignaciones = generar_asignaciones(
        cuadros, slots_libres, historial, datos.semilla
    )

    asignadas: set[tuple[date, int]] = set()
    creadas = 0
    descartadas = 0
    for a in asignaciones:
        try:
            await validar_asignacion(
                db, plan, a["cuadro_id"], a["fecha"], a["franja_id"]
            )
        except HTTPException:
            descartadas += 1
            continue
        db.add(
            GuardiaCuadro(
                plan_id=plan.id,
                cuadro_id=a["cuadro_id"],
                franja_id=a["franja_id"],
                fecha=a["fecha"],
                estado=EstadoGuardiaCuadroEnum.planificada,
            )
        )
        asignadas.add((a["fecha"], a["franja_id"]))
        creadas += 1

    plan.generado_automaticamente = True
    await db.commit()
    await db.refresh(plan)

    # Solo cuentan los slots aplicables: una guardia histórica en feriado o en un día
    # en que la franja no opera no debe sumar cobertura.
    ids_slots_aplicables = {(s["fecha"], s["franja_id"]) for s in slots_aplicables}
    cubiertas_ids = {
        clave
        for clave in ocupadas_cubiertas | asignadas
        if clave in ids_slots_aplicables
    }
    cubiertos = len(cubiertas_ids)
    sin_cubrir = [
        {
            "fecha": s["fecha"],
            "franja_id": s["franja_id"],
            "franja_nombre": s["franja_nombre"],
        }
        for s in slots_aplicables
        if (s["fecha"], s["franja_id"]) not in cubiertas_ids
    ]

    asignados_ids = {a["cuadro_id"] for a in asignaciones if (a["fecha"], a["franja_id"]) in asignadas}
    asignados_ids |= {cid for cid, n in conteo_cuadro.items() if n > 0}

    cuadros_sin_asignar = []
    for c in cuadros_db:
        if c.id in asignados_ids:
            continue
        if conteo_cuadro.get(c.id, 0) >= MAX_GUARDIAS_CUADRO_POR_MES:
            motivo = "Ya alcanzó el límite mensual en el plan"
        elif c.sin_guardia_vie_dom:
            motivo = "Marca de viernes a domingo y sin franjas entre semana"
        else:
            motivo = "No seleccionado por prioridad"
        cuadros_sin_asignar.append(
            {
                "cuadro_id": c.id,
                "nombre": f"{c.nombre} {c.apellidos}",
                "motivo": motivo,
            }
        )

    advertencias = []
    if descartadas:
        advertencias.append(
            f"{descartadas} asignaciones se descartaron por no superar la validación"
        )
    advertencias.extend(advertencias_asignaciones)

    return {
        "plan_id": plan.id,
        "slots_totales": len(slots_aplicables),
        "cubiertos": cubiertos,
        "creadas": creadas,
        "sin_cubrir": sin_cubrir,
        "cuadros_sin_asignar": cuadros_sin_asignar,
        "advertencias": advertencias,
    }
