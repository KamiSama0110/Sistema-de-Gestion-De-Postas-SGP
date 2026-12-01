from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
from datetime import date
from app.core.database import get_db
from app.core.security import require_admin
from app.core.types import IdPath, IdQuery
from app.models.usuario import Usuario
from app.models.enums import EstadoGuardiaEnum
from app.schemas.guardia import (
    GuardiaCreate,
    GuardiaUpdate,
    GuardiaResponse,
    PaginatedGuardia,
    PaginatedNovedad,
    ConfirmarLlegadaRequest,
    FinalizarGuardiaRequest,
    MarcarAusenteRequest,
    CancelarGuardiaRequest,
    NovedadCreate,
    NovedadResponse,
)
from app.services import guardia_service

router = APIRouter(prefix="/guardias", tags=["Guardias"])


@router.get("", response_model=PaginatedGuardia)
async def listar_guardias(
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    fecha: Optional[date] = None,
    estado: Optional[EstadoGuardiaEnum] = None,
    asp_id: IdQuery = None,
    posta_id: IdQuery = None,
    sin_cerrar: bool = Query(
        False,
        description="Solo guardias planificadas o activas cuyo turno terminó hace más de 24 h",
    ),
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_admin),
):
    return await guardia_service.listar_guardias(
        db, page, size, fecha, estado, asp_id, posta_id, sin_cerrar
    )


@router.post("", response_model=GuardiaResponse, status_code=201)
async def crear_guardia(
    datos: GuardiaCreate,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_admin),
):
    return await guardia_service.crear_guardia(db, datos)


@router.get("/{guardia_id}", response_model=GuardiaResponse)
async def obtener_guardia(
    guardia_id: IdPath,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_admin),
):
    return await guardia_service.get_guardia_con_tardanza(db, guardia_id)


@router.patch("/{guardia_id}", response_model=GuardiaResponse)
async def actualizar_guardia(
    guardia_id: IdPath,
    datos: GuardiaUpdate,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_admin),
):
    return await guardia_service.actualizar_guardia(db, guardia_id, datos)


@router.patch("/{guardia_id}/confirmar-llegada", response_model=GuardiaResponse)
async def confirmar_llegada(
    guardia_id: IdPath,
    datos: ConfirmarLlegadaRequest,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_admin),
):
    await guardia_service.confirmar_llegada(db, guardia_id, datos)
    return await guardia_service.get_guardia_con_tardanza(db, guardia_id)


@router.patch("/{guardia_id}/finalizar", response_model=GuardiaResponse)
async def finalizar_guardia(
    guardia_id: IdPath,
    datos: FinalizarGuardiaRequest,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_admin),
):
    await guardia_service.finalizar_guardia(db, guardia_id, datos)
    return await guardia_service.get_guardia_con_tardanza(db, guardia_id)


@router.patch("/{guardia_id}/ausente", response_model=GuardiaResponse)
async def marcar_ausente(
    guardia_id: IdPath,
    datos: MarcarAusenteRequest,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_admin),
):
    await guardia_service.marcar_ausente(db, guardia_id, datos)
    return await guardia_service.get_guardia_con_tardanza(db, guardia_id)


@router.patch("/{guardia_id}/cancelar", response_model=GuardiaResponse)
async def cancelar_guardia(
    guardia_id: IdPath,
    datos: CancelarGuardiaRequest,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_admin),
):
    await guardia_service.cancelar_guardia(db, guardia_id, datos)
    return await guardia_service.get_guardia_con_tardanza(db, guardia_id)


@router.post("/{guardia_id}/novedades", response_model=NovedadResponse, status_code=201)
async def registrar_novedad(
    guardia_id: IdPath,
    datos: NovedadCreate,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_admin),
):
    return await guardia_service.registrar_novedad(db, guardia_id, datos)


@router.get("/{guardia_id}/novedades", response_model=PaginatedNovedad)
async def listar_novedades(
    guardia_id: IdPath,
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_admin),
):
    return await guardia_service.listar_novedades(db, guardia_id, page, size)