"""Endpoints de importación desde Excel (plantilla, validación y confirmación)."""

from fastapi import APIRouter, Depends, File, Request, Response, UploadFile, status
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.limiter import limiter
from app.core.security import require_admin
from app.models.usuario import Usuario
from app.schemas.importacion import (
    ErroresRequest,
    PreviewResponse,
    ResumenImportacion,
    TipoImportacion,
)
from app.services import importacion_service
from app.services.importacion.lector import MAX_BYTES


TIPO_EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

router = APIRouter(prefix="/importaciones", tags=["Importaciones"])


def _descarga(contenido: bytes, nombre: str) -> Response:
    return Response(
        content=contenido,
        media_type=TIPO_EXCEL,
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )


async def _leer(archivo: UploadFile) -> bytes:
    contenido = await archivo.read(MAX_BYTES + 1)
    if len(contenido) > MAX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="El archivo supera el tamaño máximo de 2 MB.",
        )
    return contenido


@router.get("/{tipo}/plantilla")
@limiter.limit("10/minute")
async def descargar_plantilla(
    request: Request,
    tipo: TipoImportacion,
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_admin),
):
    contenido, nombre = await importacion_service.plantilla(db, tipo)
    return _descarga(contenido, nombre)


@router.post("/{tipo}/validar", response_model=PreviewResponse)
@limiter.limit("10/minute")
async def validar_archivo(
    request: Request,
    tipo: TipoImportacion,
    archivo: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_admin),
):
    contenido = await _leer(archivo)
    return await importacion_service.previsualizar(db, tipo, contenido, archivo.filename)


@router.post("/{tipo}/confirmar", response_model=ResumenImportacion)
@limiter.limit("5/minute")
async def confirmar_importacion(
    request: Request,
    tipo: TipoImportacion,
    archivo: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_admin),
):
    contenido = await _leer(archivo)
    return await importacion_service.confirmar(db, tipo, contenido, archivo.filename)


@router.post("/{tipo}/errores")
@limiter.limit("10/minute")
async def descargar_errores(
    request: Request,
    tipo: TipoImportacion,
    datos: ErroresRequest,
    _: Usuario = Depends(require_admin),
):
    contenido, nombre = await importacion_service.errores(tipo, datos.filas)
    return _descarga(contenido, nombre)
