from datetime import date
from typing import Optional

from pydantic import BaseModel


class PeriodoRequest(BaseModel):
    fecha_desde: date
    fecha_hasta: date


class CoberturaPosta(BaseModel):
    posta_id: int
    posta_nombre: str
    # Guardias no canceladas del periodo (cerradas + pendientes).
    planificadas: int
    # Cerradas = finalizadas + ausentes. Es la base del porcentaje.
    cerradas: int
    finalizadas: int
    ausentes: int
    # Planificadas o activas: aún sin cerrar, no entran en el porcentaje.
    pendientes: int
    porcentaje_cobertura: Optional[float] = None


class ReporteCoberturaResponse(BaseModel):
    fecha_desde: date
    fecha_hasta: date
    # finalizadas / (finalizadas + ausentes). None si no hay guardias cerradas.
    cobertura_general: Optional[float] = None
    total_planificadas: int
    total_cerradas: int
    total_finalizadas: int
    total_ausentes: int
    total_pendientes: int
    # Guardias cerradas sin cubrir (= ausentes).
    total_sin_cubrir: int
    por_posta: list[CoberturaPosta]


class AusentismoASP(BaseModel):
    asp_id: int
    asp_nombre: str
    total_ausencias: int
    justificadas: int
    injustificadas: int


class ReporteAusentismoResponse(BaseModel):
    fecha_desde: date
    fecha_hasta: date
    total_planificadas: int
    total_cerradas: int
    total_pendientes: int
    total_ausencias: int
    total_injustificadas: int
    # ausentes / (finalizadas + ausentes). None si no hay guardias cerradas.
    porcentaje_ausentismo: Optional[float] = None
    guardias_sin_cubrir: int
    por_asp: list[AusentismoASP]


class HorasASP(BaseModel):
    asp_id: int
    asp_nombre: str
    total_guardias: int
    total_horas: float


class ReporteHorasResponse(BaseModel):
    fecha_desde: date
    fecha_hasta: date
    por_asp: list[HorasASP]


class IncidenciaItem(BaseModel):
    guardia_id: int
    posta_nombre: str
    asp_nombre: str
    fecha: date
    fecha_hora: str
    tipo: str
    descripcion: str
    severidad: str


class ReporteIncidenciasResponse(BaseModel):
    fecha_desde: date
    fecha_hasta: date
    total_incidencias: int
    items: list[IncidenciaItem]


class TardanzaASP(BaseModel):
    asp_id: int
    asp_nombre: str
    total_tardanzas: int
    promedio_minutos: float
    max_minutos: int


class ReporteTardanzasResponse(BaseModel):
    fecha_desde: date
    fecha_hasta: date
    total_guardias: int
    total_tardanzas: int
    por_asp: list[TardanzaASP]