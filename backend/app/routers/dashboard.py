from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import require_admin
from app.models.usuario import Usuario
from app.schemas.dashboard import DashboardResumenResponse
from app.services import dashboard_service

router = APIRouter(prefix="/dashboard", tags=["Panel principal"])


@router.get("/resumen", response_model=DashboardResumenResponse)
async def resumen_dashboard(
    db: AsyncSession = Depends(get_db),
    _: Usuario = Depends(require_admin),
):
    """Resumen operativo de ASP y cuadros para el panel del administrador."""
    return await dashboard_service.obtener_resumen(db)
