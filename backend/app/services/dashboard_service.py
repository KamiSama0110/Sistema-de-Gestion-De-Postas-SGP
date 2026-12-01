"""Resumen agregado para el dashboard del administrador.

Reúne en una sola consulta HTTP la información operativa de los dos módulos
(ASP y Guardias de Cuadros): estado del día, alertas accionables, salud del
plan mensual, tendencia reciente y rankings. Evita que el frontend tenga que
encadenar decenas de peticiones paginadas para armar la vista.

Todas las fechas se calculan con la hora local del servidor, igual que el resto
de validaciones del backend (``datetime.now()`` / ``date.today()``).
"""

from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.asp import ASP
from app.models.cuadro import Cuadro, Feriado, FranjaCuadro
from app.models.enums import (
    EstadoASPEnum,
    EstadoGuardiaCuadroEnum,
    EstadoGuardiaEnum,
    EstadoPlanGuardiaEnum,
    SeveridadEnum,
    TipoNovedadEnum,
)
from app.models.guardia import Guardia, Novedad
from app.models.incidencia_cuadro import IncidenciaCuadro
from app.models.plan_guardia_cuadro import GuardiaCuadro, PlanGuardiaCuadro
from app.models.posta import Posta, TurnoPosta
from app.models.usuario import Usuario
from app.schemas.dashboard import (
    AlertaDashboard,
    DashboardAsp,
    DashboardCuadros,
    DashboardResumenResponse,
    DotacionIncompleta,
    FeriadoProximo,
    GuardiaAspHoy,
    GuardiaCuadroHoy,
    IncidenciaSeguimiento,
    NovedadReciente,
    PlanResumen,
    ProximaGuardiaCuadro,
    RankingItem,
    ResumenPeriodoAsp,
    SlotHoySinCubrir,
    TendenciaDia,
)
from app.services.guardia_cuadro_service import _construir_intervalo_franja
from app.services.guardia_service import calcular_tardanza, construir_intervalo_turno
from app.services.reporte_cuadro_service import _clasificar_guardias, _slots_y_feriados
from app.utils.cierre import (
    ESTADOS_ABIERTOS_CUADRO,
    condicion_asp_sin_cerrar,
    condicion_cuadro_sin_cerrar,
    vencida,
)

DIAS_PERIODO = 30
DIAS_TENDENCIA = 14
DIAS_RANKING_CUADROS = 90
DIAS_AVISO_PLAN_SIGUIENTE = 10
TOP = 5

MESES = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]

ESTADO_PLAN_LABEL = {
    EstadoPlanGuardiaEnum.borrador.value: "borrador",
    EstadoPlanGuardiaEnum.pendiente_aprobacion.value: "pendiente de aprobación",
    EstadoPlanGuardiaEnum.aprobado.value: "aprobado",
    EstadoPlanGuardiaEnum.rechazado.value: "rechazado",
}

ORDEN_NIVEL = {"error": 0, "warning": 1, "info": 2}


def _hhmm(valor) -> str:
    return str(valor)[:5]


def _pct(parte: int, total: int) -> float | None:
    return round(parte / total * 100, 1) if total else None


def _nombre_mes(anio: int, mes: int) -> str:
    return f"{MESES[mes - 1]} {anio}"


def _mes_siguiente(anio: int, mes: int) -> tuple[int, int]:
    return (anio + 1, 1) if mes == 12 else (anio, mes + 1)


def _plural(n: int, singular: str, plural: str | None = None) -> str:
    return singular if n == 1 else (plural or f"{singular}s")


# --------------------------------------------------------------------------
# Módulo ASP
# --------------------------------------------------------------------------


async def _resumen_asp(db: AsyncSession, hoy: date, ahora: datetime) -> DashboardAsp:
    # Plantilla
    por_estado_asp = dict(
        (await db.execute(select(ASP.estado, func.count()).group_by(ASP.estado))).all()
    )
    asp_activos = por_estado_asp.get(EstadoASPEnum.activo, 0)
    asp_registrados = sum(por_estado_asp.values())

    postas_activas = (
        await db.execute(select(func.count()).select_from(Posta).where(Posta.activa.is_(True)))
    ).scalar() or 0

    turnos_activos_rows = (
        (
            await db.execute(
                select(TurnoPosta)
                .join(Posta)
                .where(TurnoPosta.activo.is_(True), Posta.activa.is_(True))
                .options(selectinload(TurnoPosta.posta))
            )
        )
        .scalars()
        .all()
    )

    # Guardias de hoy
    guardias = (
        (
            await db.execute(
                select(Guardia)
                .where(Guardia.fecha == hoy)
                .options(
                    selectinload(Guardia.asp),
                    selectinload(Guardia.turno_posta).selectinload(TurnoPosta.posta),
                )
            )
        )
        .scalars()
        .all()
    )

    hoy_por_estado = {e.value: 0 for e in EstadoGuardiaEnum}
    # Por turno: guardias de hoy en cualquier estado. Canceladas y ausentes
    # ocupan cupo igual que el resto (mismo criterio que crear_guardia).
    guardias_por_turno: dict[int, int] = defaultdict(int)
    guardias_hoy: list[GuardiaAspHoy] = []
    for g in guardias:
        hoy_por_estado[g.estado.value] += 1
        turno = g.turno_posta
        guardias_por_turno[g.turno_posta_id] += 1
        inicio, _ = construir_intervalo_turno(g.fecha, turno)
        sin_llegada = g.estado == EstadoGuardiaEnum.planificada and ahora >= inicio
        tardanza = (
            calcular_tardanza(turno, g.hora_inicio_real, g.fecha) if g.hora_inicio_real else None
        )
        guardias_hoy.append(
            GuardiaAspHoy(
                id=g.id,
                asp_id=g.asp_id,
                asp_nombre=f"{g.asp.nombre} {g.asp.apellidos}" if g.asp else f"ASP #{g.asp_id}",
                posta_id=turno.posta_id,
                posta_nombre=turno.posta.nombre if turno.posta else f"Posta #{turno.posta_id}",
                turno_nombre=turno.nombre,
                hora_inicio=_hhmm(turno.hora_inicio),
                hora_fin=_hhmm(turno.hora_fin),
                estado=g.estado.value,
                tardanza_minutos=tardanza or None,
                sin_llegada=sin_llegada,
            )
        )

    # Primero lo que requiere acción, luego por horario.
    prioridad_estado = {"activa": 1, "planificada": 2, "ausente": 3, "finalizada": 4, "cancelada": 5}
    guardias_hoy.sort(
        key=lambda x: (0 if x.sin_llegada else prioridad_estado.get(x.estado, 9), x.hora_inicio, x.asp_nombre)
    )

    # Dotación incompleta: solo turnos que hoy se usan (tienen al menos una
    # guardia) y aún tienen cupos libres que se pueden planificar. Canceladas
    # y ausentes ocupan cupo, así que no generan aviso.
    # Un turno sin guardias no es un problema: simplemente no se planificó.
    dotacion_incompleta = []
    for t in turnos_activos_rows:
        asignados = guardias_por_turno.get(t.id, 0)
        requeridos = t.asp_requeridos or 1
        if asignados == 0 or asignados >= requeridos:
            continue
        dotacion_incompleta.append(
            DotacionIncompleta(
                turno_id=t.id,
                posta_id=t.posta_id,
                posta_nombre=t.posta.nombre,
                turno_nombre=t.nombre,
                horario=f"{_hhmm(t.hora_inicio)} - {_hhmm(t.hora_fin)}",
                requeridos=requeridos,
                asignados=asignados,
                por_planificar=requeridos - asignados,
            )
        )
    # Primero los turnos a los que les faltan más ASP.
    dotacion_incompleta.sort(
        key=lambda d: (d.asignados - d.requeridos, d.posta_nombre, d.horario)
    )

    # Guardias sin cerrar: siguen planificadas o activas y su turno terminó
    # hace más de 24 h. Misma regla que el filtro ``sin_cerrar`` de /guardias.
    sin_cerrar_por_estado = dict(
        (
            await db.execute(
                select(Guardia.estado, func.count())
                .select_from(Guardia)
                .join(TurnoPosta, TurnoPosta.id == Guardia.turno_posta_id)
                .where(condicion_asp_sin_cerrar(ahora))
                .group_by(Guardia.estado)
            )
        ).all()
    )
    sin_cerrar_sin_llegada = sin_cerrar_por_estado.get(EstadoGuardiaEnum.planificada, 0)
    sin_cerrar_sin_salida = sin_cerrar_por_estado.get(EstadoGuardiaEnum.activa, 0)

    # Periodo móvil (últimos 30 días)
    desde = hoy - timedelta(days=DIAS_PERIODO - 1)
    conteo_periodo = {e.value: 0 for e in EstadoGuardiaEnum}
    for estado, n in (
        await db.execute(
            select(Guardia.estado, func.count())
            .where(Guardia.fecha >= desde, Guardia.fecha <= hoy)
            .group_by(Guardia.estado)
        )
    ).all():
        conteo_periodo[estado.value] = n

    finalizadas_periodo = (
        (
            await db.execute(
                select(Guardia)
                .where(
                    Guardia.fecha >= desde,
                    Guardia.fecha <= hoy,
                    Guardia.estado == EstadoGuardiaEnum.finalizada,
                    Guardia.hora_inicio_real.is_not(None),
                )
                .options(selectinload(Guardia.turno_posta))
            )
        )
        .scalars()
        .all()
    )
    tardanzas = []
    horas = 0.0
    for g in finalizadas_periodo:
        t = calcular_tardanza(g.turno_posta, g.hora_inicio_real, g.fecha)
        if t > 0:
            tardanzas.append(t)
        if g.hora_fin_real:
            horas += max(0.0, (g.hora_fin_real - g.hora_inicio_real).total_seconds() / 3600)

    aus_injustificadas = (
        await db.execute(
            select(func.count())
            .select_from(Guardia)
            .where(
                Guardia.fecha >= desde,
                Guardia.fecha <= hoy,
                Guardia.estado == EstadoGuardiaEnum.ausente,
                func.coalesce(Guardia.motivo_ausencia, "") == "",
            )
        )
    ).scalar() or 0

    # Cumplimiento y ausentismo se calculan sobre guardias cerradas
    # (finalizadas + ausentes) y suman 100 %. Es la misma base que los
    # reportes de cobertura y ausentismo.
    fin_p = conteo_periodo["finalizada"]
    aus_p = conteo_periodo["ausente"]
    can_p = conteo_periodo["cancelada"]
    total_p = sum(conteo_periodo.values()) - can_p
    cerradas_p = fin_p + aus_p
    periodo = ResumenPeriodoAsp(
        desde=desde,
        hasta=hoy,
        total=total_p,
        finalizadas=fin_p,
        ausentes=aus_p,
        canceladas=can_p,
        pendientes=conteo_periodo["planificada"] + conteo_periodo["activa"],
        cerradas=cerradas_p,
        ausencias_injustificadas=aus_injustificadas,
        porcentaje_cumplimiento=_pct(fin_p, cerradas_p),
        porcentaje_ausentismo=_pct(aus_p, cerradas_p),
        tardanzas=len(tardanzas),
        tardanza_promedio=round(sum(tardanzas) / len(tardanzas), 1) if tardanzas else None,
        horas_trabajadas=round(horas, 1),
    )

    # Postas con menor cumplimiento en el periodo
    filas_postas = (
        await db.execute(
            select(Posta.id, Posta.nombre, Guardia.estado, func.count())
            .select_from(Guardia)
            .join(TurnoPosta, TurnoPosta.id == Guardia.turno_posta_id)
            .join(Posta, Posta.id == TurnoPosta.posta_id)
            .where(
                Guardia.fecha >= desde,
                Guardia.fecha <= hoy,
                Guardia.estado.in_([EstadoGuardiaEnum.finalizada, EstadoGuardiaEnum.ausente]),
            )
            .group_by(Posta.id, Posta.nombre, Guardia.estado)
        )
    ).all()
    postas_stats: dict[int, dict] = {}
    for pid, nombre, estado, n in filas_postas:
        s = postas_stats.setdefault(pid, {"nombre": nombre, "fin": 0, "aus": 0})
        s["fin" if estado == EstadoGuardiaEnum.finalizada else "aus"] += n
    postas_menor = sorted(
        (
            RankingItem(
                id=pid,
                nombre=s["nombre"],
                valor=_pct(s["fin"], s["fin"] + s["aus"]) or 0.0,
                total=s["fin"] + s["aus"],
                detalle=f"{s['aus']} {_plural(s['aus'], 'ausencia')} de {s['fin'] + s['aus']}",
            )
            for pid, s in postas_stats.items()
            if s["aus"] > 0
        ),
        key=lambda r: (r.valor, -r.total),
    )[:TOP]

    # ASP con más ausencias en el periodo
    filas_aus = (
        await db.execute(
            select(
                ASP.id,
                ASP.nombre,
                ASP.apellidos,
                func.count(),
                func.count(Guardia.motivo_ausencia),
            )
            .select_from(Guardia)
            .join(ASP, ASP.id == Guardia.asp_id)
            .where(
                Guardia.fecha >= desde,
                Guardia.fecha <= hoy,
                Guardia.estado == EstadoGuardiaEnum.ausente,
            )
            .group_by(ASP.id, ASP.nombre, ASP.apellidos)
            .order_by(func.count().desc(), ASP.apellidos)
            .limit(TOP)
        )
    ).all()
    asp_mas_ausencias = [
        RankingItem(
            id=aid,
            nombre=f"{nombre} {apellidos}",
            valor=total,
            total=total,
            detalle=f"{total - justificadas} sin justificar",
        )
        for aid, nombre, apellidos, total, justificadas in filas_aus
    ]

    # Novedades graves recientes (7 días)
    novedades = (
        (
            await db.execute(
                select(Novedad)
                .join(Guardia)
                .where(
                    Novedad.severidad.in_([SeveridadEnum.alta, SeveridadEnum.critica]),
                    Novedad.fecha_hora >= ahora - timedelta(days=7),
                )
                .options(
                    selectinload(Novedad.guardia).selectinload(Guardia.asp),
                    selectinload(Novedad.guardia)
                    .selectinload(Guardia.turno_posta)
                    .selectinload(TurnoPosta.posta),
                )
                .order_by(Novedad.fecha_hora.desc())
                .limit(TOP)
            )
        )
        .scalars()
        .all()
    )
    novedades_graves = [
        NovedadReciente(
            id=n.id,
            guardia_id=n.guardia_id,
            fecha_hora=n.fecha_hora,
            tipo=n.tipo.value,
            severidad=n.severidad.value,
            descripcion=n.descripcion,
            asp_nombre=f"{n.guardia.asp.nombre} {n.guardia.asp.apellidos}",
            posta_nombre=n.guardia.turno_posta.posta.nombre,
        )
        for n in novedades
    ]

    return DashboardAsp(
        asp_activos=asp_activos,
        asp_registrados=asp_registrados,
        asp_no_disponibles=asp_registrados - asp_activos - por_estado_asp.get(EstadoASPEnum.baja_definitiva, 0),
        postas_activas=postas_activas,
        turnos_activos=len(turnos_activos_rows),
        hoy_por_estado=hoy_por_estado,
        hoy_total=len(guardias) - hoy_por_estado["cancelada"],
        hoy_presentes=hoy_por_estado["activa"] + hoy_por_estado["finalizada"],
        hoy_sin_llegada=sum(1 for g in guardias_hoy if g.sin_llegada),
        guardias_hoy=guardias_hoy,
        dotacion_incompleta=dotacion_incompleta,
        pendientes_cierre=sin_cerrar_sin_llegada + sin_cerrar_sin_salida,
        sin_cerrar_sin_llegada=sin_cerrar_sin_llegada,
        sin_cerrar_sin_salida=sin_cerrar_sin_salida,
        periodo=periodo,
        postas_menor_cumplimiento=postas_menor,
        asp_mas_ausencias=asp_mas_ausencias,
        novedades_graves=novedades_graves,
    )


# --------------------------------------------------------------------------
# Módulo de cuadros
# --------------------------------------------------------------------------


async def _get_plan(db: AsyncSession, anio: int, mes: int) -> PlanGuardiaCuadro | None:
    return (
        await db.execute(
            select(PlanGuardiaCuadro).where(
                PlanGuardiaCuadro.anio == anio, PlanGuardiaCuadro.mes == mes
            )
        )
    ).scalar_one_or_none()


async def _resumen_plan(
    db: AsyncSession, anio: int, mes: int, hoy: date, ahora: datetime
) -> tuple[PlanResumen, PlanGuardiaCuadro | None, list, list]:
    """Devuelve el resumen del plan, el plan, los slots sin cubrir y las guardias en slot."""
    plan = await _get_plan(db, anio, mes)
    slots, _ = await _slots_y_feriados(db, anio, mes)
    dias_para_inicio = (date(anio, mes, 1) - hoy).days
    if plan is None:
        return (
            PlanResumen(
                anio=anio,
                mes=mes,
                slots_totales=len(slots),
                sin_cubrir=len(slots),
                dias_para_inicio=dias_para_inicio if dias_para_inicio > 0 else None,
            ),
            None,
            [],
            [],
        )

    guardias = (
        (
            await db.execute(
                select(GuardiaCuadro)
                .where(GuardiaCuadro.plan_id == plan.id)
                .options(selectinload(GuardiaCuadro.cuadro), selectinload(GuardiaCuadro.franja))
            )
        )
        .scalars()
        .all()
    )
    en_slot, cubiertos, sin_cubrir, _ = _clasificar_guardias(slots, guardias)
    conteos = {e: 0 for e in EstadoGuardiaCuadroEnum}
    # Pendientes vencidas: su franja terminó hace más de 24 h y nadie registró
    # el resultado. No entran en el cumplimiento, pero se informan para que el
    # porcentaje no parezca mejor de lo que es. Solo en planes aprobados, igual
    # que el filtro ``sin_cerrar`` de /guardias-cuadro.
    aprobado = plan.estado == EstadoPlanGuardiaEnum.aprobado
    sin_cerrar = 0
    for g in en_slot:
        conteos[g.estado] += 1
        if (
            aprobado
            and g.estado in ESTADOS_ABIERTOS_CUADRO
            and vencida(_construir_intervalo_franja(g.fecha, g.franja)[1], ahora)
        ):
            sin_cerrar += 1
    fin = conteos[EstadoGuardiaCuadroEnum.finalizada]
    inc = conteos[EstadoGuardiaCuadroEnum.incumplida]
    pendientes = conteos[EstadoGuardiaCuadroEnum.planificada] + conteos[EstadoGuardiaCuadroEnum.activa]
    return (
        PlanResumen(
            id=plan.id,
            anio=anio,
            mes=mes,
            estado=plan.estado.value,
            slots_totales=len(slots),
            cubiertos=cubiertos,
            sin_cubrir=len(sin_cubrir),
            planificadas=conteos[EstadoGuardiaCuadroEnum.planificada],
            activas=conteos[EstadoGuardiaCuadroEnum.activa],
            finalizadas=fin,
            incumplidas=inc,
            canceladas=conteos[EstadoGuardiaCuadroEnum.cancelada],
            sin_cerrar=sin_cerrar,
            proximas=pendientes - sin_cerrar,
            porcentaje_cobertura=round(min(100.0, cubiertos / len(slots) * 100), 1) if slots else None,
            porcentaje_cumplimiento=_pct(fin, fin + inc),
            dias_para_inicio=dias_para_inicio if dias_para_inicio > 0 else None,
        ),
        plan,
        sin_cubrir,
        en_slot,
    )


def _solo_aprobados():
    return PlanGuardiaCuadro.estado == EstadoPlanGuardiaEnum.aprobado


async def _resumen_cuadros(db: AsyncSession, hoy: date, ahora: datetime) -> DashboardCuadros:
    cuadros_activos = (
        await db.execute(select(func.count()).select_from(Cuadro).where(Cuadro.activo.is_(True)))
    ).scalar() or 0
    con_cuenta = select(Usuario.cuadro_id).where(Usuario.cuadro_id.is_not(None))
    cuadros_sin_cuenta = (
        await db.execute(
            select(func.count())
            .select_from(Cuadro)
            .where(Cuadro.activo.is_(True), Cuadro.id.not_in(con_cuenta))
        )
    ).scalar() or 0

    plan_actual, plan, sin_cubrir_mes, en_slot = await _resumen_plan(
        db, hoy.year, hoy.month, hoy, ahora
    )
    sig_anio, sig_mes = _mes_siguiente(hoy.year, hoy.month)
    plan_siguiente, _, _, _ = await _resumen_plan(db, sig_anio, sig_mes, hoy, ahora)

    cuadros_con_guardia = {
        g.cuadro_id for g in en_slot if g.estado != EstadoGuardiaCuadroEnum.cancelada
    }
    cuadros_sin_guardia_mes = max(0, cuadros_activos - len(cuadros_con_guardia)) if plan else 0

    feriado_hoy = (
        await db.execute(select(Feriado.descripcion).where(func.date(Feriado.fecha) == hoy))
    ).scalar_one_or_none()

    # Guardias de hoy (solo planes aprobados: los borradores no son operativos)
    guardias = (
        (
            await db.execute(
                select(GuardiaCuadro)
                .join(PlanGuardiaCuadro)
                .where(GuardiaCuadro.fecha == hoy, _solo_aprobados())
                .options(
                    selectinload(GuardiaCuadro.cuadro),
                    selectinload(GuardiaCuadro.franja),
                    selectinload(GuardiaCuadro.incidencias),
                )
            )
        )
        .scalars()
        .all()
    )
    guardias_hoy = []
    for g in guardias:
        inicio, _ = _construir_intervalo_franja(g.fecha, g.franja)
        c = g.cuadro
        guardias_hoy.append(
            GuardiaCuadroHoy(
                id=g.id,
                cuadro_id=g.cuadro_id,
                cuadro_nombre=g.cuadro_nombre,
                cargo=c.cargo if c else None,
                area=c.area if c else None,
                telefono=c.telefono if c else None,
                franja_id=g.franja_id,
                franja_nombre=g.franja_nombre,
                hora_inicio=g.franja.hora_inicio,
                hora_fin=g.franja.hora_fin,
                estado=g.estado.value,
                inicio_real=g.inicio_real,
                fin_real=g.fin_real,
                sin_llegada=g.estado == EstadoGuardiaCuadroEnum.planificada
                and ahora >= inicio,
                incidencias=len(g.incidencias),
            )
        )
    guardias_hoy.sort(key=lambda x: (x.hora_inicio, x.cuadro_nombre))

    slots_hoy_sin_cubrir = []
    if plan is not None:
        franjas_por_id = {}
        for s in sin_cubrir_mes:
            if s.fecha == hoy:
                franjas_por_id[s.franja_id] = s
        if franjas_por_id:
            franjas = (
                (await db.execute(select(FranjaCuadro).where(FranjaCuadro.id.in_(franjas_por_id))))
                .scalars()
                .all()
            )
            for f in franjas:
                s = franjas_por_id[f.id]
                slots_hoy_sin_cubrir.append(
                    SlotHoySinCubrir(
                        franja_id=f.id,
                        franja_nombre=f.nombre,
                        horario=f"{f.hora_inicio} - {f.hora_fin}",
                        cancelada=s.cancelada,
                    )
                )

    # Guardias sin cerrar: franja terminada hace más de 24 h y todavía
    # planificada o activa. Misma regla que el filtro ``sin_cerrar``.
    sin_cerrar_por_estado = dict(
        (
            await db.execute(
                select(GuardiaCuadro.estado, func.count())
                .select_from(GuardiaCuadro)
                .join(FranjaCuadro, FranjaCuadro.id == GuardiaCuadro.franja_id)
                .join(PlanGuardiaCuadro, PlanGuardiaCuadro.id == GuardiaCuadro.plan_id)
                .where(condicion_cuadro_sin_cerrar(ahora))
                .group_by(GuardiaCuadro.estado)
            )
        ).all()
    )
    sin_cerrar_sin_llegada = sin_cerrar_por_estado.get(EstadoGuardiaCuadroEnum.planificada, 0)
    sin_cerrar_sin_salida = sin_cerrar_por_estado.get(EstadoGuardiaCuadroEnum.activa, 0)

    # Incidencias del periodo y pendientes de seguimiento
    desde = hoy - timedelta(days=DIAS_PERIODO - 1)
    base_inc = (
        select(IncidenciaCuadro)
        .join(GuardiaCuadro, GuardiaCuadro.id == IncidenciaCuadro.guardia_cuadro_id)
        .join(PlanGuardiaCuadro, PlanGuardiaCuadro.id == GuardiaCuadro.plan_id)
        .where(_solo_aprobados())
    )
    por_sev = {s.value: 0 for s in SeveridadEnum}
    for sev, n in (
        await db.execute(
            select(IncidenciaCuadro.severidad, func.count())
            .select_from(IncidenciaCuadro)
            .join(GuardiaCuadro, GuardiaCuadro.id == IncidenciaCuadro.guardia_cuadro_id)
            .join(PlanGuardiaCuadro, PlanGuardiaCuadro.id == GuardiaCuadro.plan_id)
            .where(
                _solo_aprobados(),
                func.date(IncidenciaCuadro.fecha_hora) >= desde,
                func.date(IncidenciaCuadro.fecha_hora) <= hoy,
            )
            .group_by(IncidenciaCuadro.severidad)
        )
    ).all():
        por_sev[sev.value] = n

    seg_query = base_inc.where(IncidenciaCuadro.requiere_seguimiento.is_(True))
    seguimiento_total = (
        await db.execute(select(func.count()).select_from(seg_query.subquery()))
    ).scalar() or 0
    orden_sev = {"critica": 0, "alta": 1, "media": 2, "baja": 3}
    seguimiento = (
        (
            await db.execute(
                seg_query.options(
                    selectinload(IncidenciaCuadro.guardia).selectinload(GuardiaCuadro.cuadro)
                )
                .order_by(IncidenciaCuadro.fecha_hora.desc())
                .limit(50)
            )
        )
        .scalars()
        .all()
    )
    seguimiento = sorted(
        seguimiento, key=lambda i: (orden_sev.get(i.severidad.value, 9), -i.fecha_hora.timestamp())
    )[:TOP]

    # Incumplimientos
    inc_total, inc_justificadas = (
        await db.execute(
            select(func.count(), func.count().filter(GuardiaCuadro.justificada.is_(True)))
            .select_from(GuardiaCuadro)
            .join(PlanGuardiaCuadro)
            .where(
                _solo_aprobados(),
                GuardiaCuadro.estado == EstadoGuardiaCuadroEnum.incumplida,
                GuardiaCuadro.fecha >= desde,
                GuardiaCuadro.fecha <= hoy,
            )
        )
    ).one()

    desde_rank = hoy - timedelta(days=DIAS_RANKING_CUADROS - 1)
    filas_rank = (
        await db.execute(
            select(
                Cuadro.id,
                Cuadro.nombre,
                Cuadro.apellidos,
                func.count(),
                func.count().filter(GuardiaCuadro.justificada.is_not(True)),
            )
            .select_from(GuardiaCuadro)
            .join(PlanGuardiaCuadro, PlanGuardiaCuadro.id == GuardiaCuadro.plan_id)
            .join(Cuadro, Cuadro.id == GuardiaCuadro.cuadro_id)
            .where(
                _solo_aprobados(),
                GuardiaCuadro.estado == EstadoGuardiaCuadroEnum.incumplida,
                GuardiaCuadro.fecha >= desde_rank,
                GuardiaCuadro.fecha <= hoy,
            )
            .group_by(Cuadro.id, Cuadro.nombre, Cuadro.apellidos)
            .order_by(func.count().desc(), Cuadro.apellidos)
            .limit(TOP)
        )
    ).all()
    ranking = [
        RankingItem(
            id=cid,
            nombre=f"{nombre} {apellidos}",
            valor=total,
            total=total,
            detalle=f"{injust} sin justificar",
        )
        for cid, nombre, apellidos, total, injust in filas_rank
    ]

    # Próximas guardias (7 días) y feriados (60 días)
    proximas = (
        (
            await db.execute(
                select(GuardiaCuadro)
                .join(PlanGuardiaCuadro)
                .where(
                    _solo_aprobados(),
                    GuardiaCuadro.fecha > hoy,
                    GuardiaCuadro.fecha <= hoy + timedelta(days=7),
                    GuardiaCuadro.estado == EstadoGuardiaCuadroEnum.planificada,
                )
                .options(selectinload(GuardiaCuadro.cuadro), selectinload(GuardiaCuadro.franja))
                .order_by(GuardiaCuadro.fecha, GuardiaCuadro.franja_id)
                .limit(8)
            )
        )
        .scalars()
        .all()
    )
    feriados = (
        (
            await db.execute(
                select(Feriado)
                .where(func.date(Feriado.fecha) > hoy, func.date(Feriado.fecha) <= hoy + timedelta(days=60))
                .order_by(Feriado.fecha)
                .limit(4)
            )
        )
        .scalars()
        .all()
    )

    return DashboardCuadros(
        cuadros_activos=cuadros_activos,
        cuadros_sin_cuenta=cuadros_sin_cuenta,
        cuadros_sin_guardia_mes=cuadros_sin_guardia_mes,
        feriado_hoy=feriado_hoy,
        guardias_hoy=guardias_hoy,
        slots_hoy_sin_cubrir=slots_hoy_sin_cubrir,
        pendientes_cierre=sin_cerrar_sin_llegada + sin_cerrar_sin_salida,
        sin_cerrar_sin_llegada=sin_cerrar_sin_llegada,
        sin_cerrar_sin_salida=sin_cerrar_sin_salida,
        plan_actual=plan_actual,
        plan_siguiente=plan_siguiente,
        incidencias_periodo=sum(por_sev.values()),
        incidencias_periodo_por_severidad=por_sev,
        incidencias_seguimiento_total=seguimiento_total,
        incidencias_seguimiento=[
            IncidenciaSeguimiento(
                id=i.id,
                guardia_cuadro_id=i.guardia_cuadro_id,
                fecha_hora=i.fecha_hora,
                tipo=i.tipo.value,
                severidad=i.severidad.value,
                descripcion=i.descripcion,
                cuadro_nombre=i.cuadro_nombre,
            )
            for i in seguimiento
        ],
        incumplimientos_periodo=inc_total,
        incumplimientos_injustificados_periodo=inc_total - inc_justificadas,
        cuadros_mas_incumplimientos=ranking,
        proximas_guardias=[
            ProximaGuardiaCuadro(
                id=g.id,
                fecha=g.fecha,
                franja_nombre=g.franja_nombre,
                hora_inicio=g.franja.hora_inicio,
                cuadro_nombre=g.cuadro_nombre,
                telefono=g.cuadro.telefono if g.cuadro else None,
            )
            for g in proximas
        ],
        proximos_feriados=[
            FeriadoProximo(
                fecha=f.fecha.date(),
                descripcion=f.descripcion,
                dias_restantes=(f.fecha.date() - hoy).days,
            )
            for f in feriados
        ],
    )


# --------------------------------------------------------------------------
# Tendencia
# --------------------------------------------------------------------------


async def _tendencia(db: AsyncSession, hoy: date) -> list[TendenciaDia]:
    desde = hoy - timedelta(days=DIAS_TENDENCIA - 1)
    dias = {desde + timedelta(days=i): TendenciaDia(fecha=desde + timedelta(days=i)) for i in range(DIAS_TENDENCIA)}

    for fecha, estado, n in (
        await db.execute(
            select(Guardia.fecha, Guardia.estado, func.count())
            .where(Guardia.fecha >= desde, Guardia.fecha <= hoy)
            .group_by(Guardia.fecha, Guardia.estado)
        )
    ).all():
        d = dias[fecha]
        if estado == EstadoGuardiaEnum.finalizada:
            d.asp_finalizadas += n
        elif estado == EstadoGuardiaEnum.ausente:
            d.asp_ausentes += n
        elif estado in (EstadoGuardiaEnum.planificada, EstadoGuardiaEnum.activa):
            d.asp_pendientes += n

    for fecha, estado, n in (
        await db.execute(
            select(GuardiaCuadro.fecha, GuardiaCuadro.estado, func.count())
            .join(PlanGuardiaCuadro)
            .where(_solo_aprobados(), GuardiaCuadro.fecha >= desde, GuardiaCuadro.fecha <= hoy)
            .group_by(GuardiaCuadro.fecha, GuardiaCuadro.estado)
        )
    ).all():
        d = dias[fecha]
        if estado == EstadoGuardiaCuadroEnum.finalizada:
            d.cuadros_finalizadas += n
        elif estado == EstadoGuardiaCuadroEnum.incumplida:
            d.cuadros_incumplidas += n
        elif estado in (EstadoGuardiaCuadroEnum.planificada, EstadoGuardiaCuadroEnum.activa):
            d.cuadros_pendientes += n

    fecha_inc = func.date(IncidenciaCuadro.fecha_hora)
    for fecha, n in (
        await db.execute(
            select(fecha_inc, func.count())
            .where(fecha_inc >= desde, fecha_inc <= hoy)
            .group_by(fecha_inc)
        )
    ).all():
        if fecha in dias:
            dias[fecha].incidencias += n

    fecha_nov = func.date(Novedad.fecha_hora)
    for fecha, n in (
        await db.execute(
            select(fecha_nov, func.count())
            .where(
                fecha_nov >= desde,
                fecha_nov <= hoy,
                Novedad.tipo == TipoNovedadEnum.incidente,
            )
            .group_by(fecha_nov)
        )
    ).all():
        if fecha in dias:
            dias[fecha].incidencias += n

    return list(dias.values())


# --------------------------------------------------------------------------
# Alertas
# --------------------------------------------------------------------------


def _alertas(asp: DashboardAsp, cuadros: DashboardCuadros, hoy: date) -> list[AlertaDashboard]:
    alertas: list[AlertaDashboard] = []
    add = alertas.append

    # --- ASP
    criticas = [n for n in asp.novedades_graves if n.severidad == "critica"]
    if criticas:
        n = len(criticas)
        add(AlertaDashboard(
            nivel="error", modulo="asp", cantidad=n,
            titulo=f"{n} {_plural(n, 'novedad crítica', 'novedades críticas')} en los últimos 7 días",
            detalle=f"Última: {criticas[0].posta_nombre} — {criticas[0].descripcion[:90]}",
            ruta="guardias", query={"detalle": str(criticas[0].guardia_id)},
        ))
    if asp.dotacion_incompleta:
        n = len(asp.dotacion_incompleta)
        faltan = sum(d.por_planificar for d in asp.dotacion_incompleta)
        # Postas en el mismo orden que la lista del dashboard (más faltantes primero).
        postas: list[str] = []
        for d in asp.dotacion_incompleta:
            if d.posta_nombre not in postas:
                postas.append(d.posta_nombre)
        add(AlertaDashboard(
            nivel="warning", modulo="asp", cantidad=n,
            titulo=f"{n} {_plural(n, 'turno')} con dotación incompleta hoy",
            detalle=(
                f"Faltan {faltan} ASP por planificar. "
                f"Postas: {', '.join(postas[:3])}{'…' if len(postas) > 3 else ''}"
            ),
            ancla="dotacion-incompleta",
        ))
    if asp.sin_cerrar_sin_llegada:
        n = asp.sin_cerrar_sin_llegada
        add(AlertaDashboard(
            nivel="warning", modulo="asp", cantidad=n,
            titulo=f"{n} {_plural(n, 'guardia')} de ASP sin llegada registrada",
            detalle="El turno terminó hace más de 24 h y sigue planificada: confirme la llegada o márquela ausente.",
            ruta="guardias", query={"sin_cerrar": "1", "estado": "planificada"},
        ))
    if asp.sin_cerrar_sin_salida:
        n = asp.sin_cerrar_sin_salida
        add(AlertaDashboard(
            nivel="warning", modulo="asp", cantidad=n,
            titulo=f"{n} {_plural(n, 'guardia')} de ASP sin salida registrada",
            detalle="El turno terminó hace más de 24 h y sigue activa: registre la finalización.",
            ruta="guardias", query={"sin_cerrar": "1", "estado": "activa"},
        ))

    # --- Cuadros
    pa = cuadros.plan_actual
    nombre_mes = _nombre_mes(pa.anio, pa.mes)
    if pa.estado is None:
        add(AlertaDashboard(
            nivel="error", modulo="cuadros",
            titulo=f"No existe plan de guardia de cuadros para {nombre_mes}",
            detalle="Cree y genere el plan mensual para que haya cuadros de guardia.",
            ruta="planes-cuadro",
        ))
    elif pa.estado != EstadoPlanGuardiaEnum.aprobado.value:
        add(AlertaDashboard(
            nivel="error", modulo="cuadros",
            titulo=f"El plan de {nombre_mes} está {ESTADO_PLAN_LABEL.get(pa.estado, pa.estado)}",
            detalle="Las guardias solo son operativas cuando el plan está aprobado.",
            ruta="plan-cuadro-detalle", params={"id": str(pa.id)},
        ))
    if cuadros.slots_hoy_sin_cubrir and pa.estado == EstadoPlanGuardiaEnum.aprobado.value:
        franjas = ", ".join(s.franja_nombre for s in cuadros.slots_hoy_sin_cubrir)
        n = len(cuadros.slots_hoy_sin_cubrir)
        add(AlertaDashboard(
            nivel="error", modulo="cuadros", cantidad=n,
            titulo=f"Hoy hay {n} {_plural(n, 'franja')} sin cuadro de guardia",
            detalle=f"Sin cubrir: {franjas}.",
            ruta="plan-cuadro-detalle", params={"id": str(pa.id)},
        ))
    if cuadros.sin_cerrar_sin_llegada:
        n = cuadros.sin_cerrar_sin_llegada
        add(AlertaDashboard(
            nivel="warning", modulo="cuadros", cantidad=n,
            titulo=f"{n} {_plural(n, 'guardia')} de cuadros sin llegada registrada",
            detalle="La franja terminó hace más de 24 h y sigue planificada: registre el inicio o el incumplimiento.",
            ruta="operativo-cuadro", query={"sin_cerrar": "1", "estado": "planificada"},
        ))
    if cuadros.sin_cerrar_sin_salida:
        n = cuadros.sin_cerrar_sin_salida
        add(AlertaDashboard(
            nivel="warning", modulo="cuadros", cantidad=n,
            titulo=f"{n} {_plural(n, 'guardia')} de cuadros sin salida registrada",
            detalle="La franja terminó hace más de 24 h y sigue activa: registre la finalización.",
            ruta="operativo-cuadro", query={"sin_cerrar": "1", "estado": "activa"},
        ))
    if cuadros.incidencias_seguimiento_total:
        n = cuadros.incidencias_seguimiento_total
        add(AlertaDashboard(
            nivel="warning", modulo="cuadros", cantidad=n,
            titulo=f"{n} {_plural(n, 'incidencia')} de cuadros {_plural(n, 'pendiente')} de seguimiento",
            detalle="Márquelas como atendidas cuando se hayan resuelto.",
            ruta="incidencias-cuadro", query={"seguimiento": "1"},
        ))
    if (
        pa.estado == EstadoPlanGuardiaEnum.aprobado.value
        and pa.sin_cubrir > len(cuadros.slots_hoy_sin_cubrir)
    ):
        n = pa.sin_cubrir - len(cuadros.slots_hoy_sin_cubrir)
        add(AlertaDashboard(
            nivel="info", modulo="cuadros", cantidad=n,
            titulo=f"{n} {_plural(n, 'franja')} de {nombre_mes} sin cubrir",
            detalle="Revise el calendario del plan para asignarlas.",
            ruta="plan-cuadro-detalle", params={"id": str(pa.id)},
        ))

    ps = cuadros.plan_siguiente
    nombre_sig = _nombre_mes(ps.anio, ps.mes)
    dias = ps.dias_para_inicio or 0
    if ps.estado != EstadoPlanGuardiaEnum.aprobado.value:
        cerca = dias <= DIAS_AVISO_PLAN_SIGUIENTE
        estado_txt = (
            "aún no se ha creado" if ps.estado is None
            else f"está {ESTADO_PLAN_LABEL.get(ps.estado, ps.estado)}"
        )
        add(AlertaDashboard(
            nivel="warning" if cerca else "info", modulo="cuadros",
            titulo=f"El plan de {nombre_sig} {estado_txt}",
            detalle=f"Faltan {dias} {_plural(dias, 'día')} para que empiece el mes.",
            ruta="plan-cuadro-detalle" if ps.id else "planes-cuadro",
            params={"id": str(ps.id)} if ps.id else {},
        ))
    if cuadros.cuadros_sin_cuenta:
        n = cuadros.cuadros_sin_cuenta
        add(AlertaDashboard(
            nivel="info", modulo="cuadros", cantidad=n,
            titulo=f"{n} {_plural(n, 'cuadro')} activos sin cuenta de acceso",
            detalle="No podrán ver su panel ni registrar incidencias.",
            ruta="cuadros",
        ))

    alertas.sort(key=lambda a: ORDEN_NIVEL[a.nivel])
    return alertas


async def obtener_resumen(db: AsyncSession) -> DashboardResumenResponse:
    ahora = datetime.now()
    hoy = ahora.date()
    asp = await _resumen_asp(db, hoy, ahora)
    cuadros = await _resumen_cuadros(db, hoy, ahora)
    tendencia = await _tendencia(db, hoy)
    return DashboardResumenResponse(
        fecha=hoy,
        generado_en=ahora,
        alertas=_alertas(asp, cuadros, hoy),
        asp=asp,
        cuadros=cuadros,
        tendencia=tendencia,
    )
