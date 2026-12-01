from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel


NivelAlerta = Literal["error", "warning", "info"]
ModuloAlerta = Literal["asp", "cuadros", "general"]


class AlertaDashboard(BaseModel):
    """Aviso accionable que se muestra en el bloque "Requiere atención"."""

    nivel: NivelAlerta
    modulo: ModuloAlerta
    titulo: str
    detalle: Optional[str] = None
    cantidad: Optional[int] = None
    ruta: Optional[str] = None
    params: dict[str, str] = {}
    query: dict[str, str] = {}


# --------------------------------------------------------------------------
# Operativo ASP
# --------------------------------------------------------------------------


class GuardiaAspHoy(BaseModel):
    id: int
    asp_id: int
    asp_nombre: str
    posta_id: int
    posta_nombre: str
    turno_nombre: str
    hora_inicio: str
    hora_fin: str
    estado: str
    tardanza_minutos: Optional[int] = None
    retrasada: bool = False


class DotacionIncompleta(BaseModel):
    turno_id: int
    posta_nombre: str
    turno_nombre: str
    horario: str
    requeridos: int
    asignados: int


class ResumenPeriodoAsp(BaseModel):
    desde: date
    hasta: date
    total: int
    finalizadas: int
    ausentes: int
    canceladas: int
    pendientes: int
    porcentaje_cumplimiento: Optional[float] = None
    porcentaje_ausentismo: Optional[float] = None
    tardanzas: int
    tardanza_promedio: Optional[float] = None
    horas_trabajadas: float


class RankingItem(BaseModel):
    id: int
    nombre: str
    valor: float
    total: int = 0
    detalle: Optional[str] = None


class NovedadReciente(BaseModel):
    id: int
    guardia_id: int
    fecha_hora: datetime
    tipo: str
    severidad: str
    descripcion: str
    asp_nombre: str
    posta_nombre: str


class DashboardAsp(BaseModel):
    asp_activos: int
    asp_registrados: int
    asp_no_disponibles: int
    postas_activas: int
    turnos_activos: int
    hoy_por_estado: dict[str, int]
    hoy_total: int
    hoy_presentes: int
    hoy_retrasadas: int
    guardias_hoy: list[GuardiaAspHoy]
    dotacion_incompleta: list[DotacionIncompleta]
    pendientes_cierre: int
    periodo: ResumenPeriodoAsp
    postas_menor_cumplimiento: list[RankingItem]
    asp_mas_ausencias: list[RankingItem]
    novedades_graves: list[NovedadReciente]


# --------------------------------------------------------------------------
# Guardias de cuadros
# --------------------------------------------------------------------------


class GuardiaCuadroHoy(BaseModel):
    id: int
    cuadro_id: int
    cuadro_nombre: str
    cargo: Optional[str] = None
    area: Optional[str] = None
    telefono: Optional[str] = None
    franja_id: int
    franja_nombre: str
    hora_inicio: str
    hora_fin: str
    estado: str
    inicio_real: Optional[datetime] = None
    fin_real: Optional[datetime] = None
    retrasada: bool = False
    incidencias: int = 0


class SlotHoySinCubrir(BaseModel):
    franja_id: int
    franja_nombre: str
    horario: str
    cancelada: bool


class PlanResumen(BaseModel):
    id: Optional[int] = None
    anio: int
    mes: int
    estado: Optional[str] = None
    slots_totales: int = 0
    cubiertos: int = 0
    sin_cubrir: int = 0
    planificadas: int = 0
    activas: int = 0
    finalizadas: int = 0
    incumplidas: int = 0
    canceladas: int = 0
    porcentaje_cobertura: Optional[float] = None
    porcentaje_cumplimiento: Optional[float] = None
    dias_para_inicio: Optional[int] = None


class IncidenciaSeguimiento(BaseModel):
    id: int
    guardia_cuadro_id: int
    fecha_hora: datetime
    tipo: str
    severidad: str
    descripcion: str
    cuadro_nombre: str


class ProximaGuardiaCuadro(BaseModel):
    id: int
    fecha: date
    franja_nombre: str
    hora_inicio: str
    cuadro_nombre: str
    telefono: Optional[str] = None


class FeriadoProximo(BaseModel):
    fecha: date
    descripcion: str
    dias_restantes: int


class DashboardCuadros(BaseModel):
    cuadros_activos: int
    cuadros_sin_cuenta: int
    cuadros_sin_guardia_mes: int
    feriado_hoy: Optional[str] = None
    guardias_hoy: list[GuardiaCuadroHoy]
    slots_hoy_sin_cubrir: list[SlotHoySinCubrir]
    pendientes_cierre: int
    plan_actual: PlanResumen
    plan_siguiente: PlanResumen
    incidencias_periodo: int
    incidencias_periodo_por_severidad: dict[str, int]
    incidencias_seguimiento_total: int
    incidencias_seguimiento: list[IncidenciaSeguimiento]
    incumplimientos_periodo: int
    incumplimientos_injustificados_periodo: int
    cuadros_mas_incumplimientos: list[RankingItem]
    proximas_guardias: list[ProximaGuardiaCuadro]
    proximos_feriados: list[FeriadoProximo]


# --------------------------------------------------------------------------
# Tendencia y respuesta
# --------------------------------------------------------------------------


class TendenciaDia(BaseModel):
    fecha: date
    asp_finalizadas: int = 0
    asp_ausentes: int = 0
    asp_pendientes: int = 0
    cuadros_finalizadas: int = 0
    cuadros_incumplidas: int = 0
    cuadros_pendientes: int = 0
    incidencias: int = 0


class DashboardResumenResponse(BaseModel):
    fecha: date
    generado_en: datetime
    alertas: list[AlertaDashboard]
    asp: DashboardAsp
    cuadros: DashboardCuadros
    tendencia: list[TendenciaDia]
