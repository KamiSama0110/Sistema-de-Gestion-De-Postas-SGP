import logging
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.database import AsyncSessionLocal, get_db
from app.core.limiter import limiter
from app.core.errores import manejar_error_http, manejar_error_validacion, manejar_limite_solicitudes
from app.services.token_service import limpiar_access_tokens_expirados
from app.routers import auth, dashboard, asp, cargo, posta, guardia, reporte, reporte_cuadro, auditoria, cuadro, franja, feriado, plan, guardia_cuadro, incidencias_cuadro, mis_guardias, importacion
import app.services.auditoria_service

logger = logging.getLogger(__name__)


def avisos_de_arranque(configuracion=settings) -> None:
    if configuracion.SEED_DB and not configuracion.DEBUG:
        logger.warning(
            "SEED_DB está activado con DEBUG=false. El seed recrea datos y es solo para demostración."
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    avisos_de_arranque(settings)
    if settings.SEED_DB:
        try:
            logger.info("SEED_DB=true — ejecutando seed de base de datos")
            import importlib
            seed_module = importlib.import_module("seed")
            await seed_module.seed()
        except Exception as e:
            logger.error(f"Error ejecutando seed: {e}")

    try:
        async with AsyncSessionLocal() as db:
            eliminados = await limpiar_access_tokens_expirados(db)
            await db.commit()
            if eliminados:
                logger.info("Limpieza de access tokens expirados: %s", eliminados)
    except Exception:
        logger.exception("No se pudo limpiar la blacklist de access tokens expirados")

    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
    lifespan=lifespan,
)

app.state.limiter = limiter
# Mensajes de error en español (validación, HTTP por defecto y límite de intentos).
app.add_exception_handler(RateLimitExceeded, manejar_limite_solicitudes)
app.add_exception_handler(RequestValidationError, manejar_error_validacion)
app.add_exception_handler(StarletteHTTPException, manejar_error_http)

MAX_BODY_BYTES = 2 * 1024 * 1024  # 2 MB


class _CuerpoDemasiadoGrande(Exception):
    pass


def _respuesta_cuerpo_grande():
    return JSONResponse(
        status_code=413,
        content={"detail": "El cuerpo de la solicitud supera el tamaño máximo permitido"},
    )


@app.middleware("http")
async def limitar_tamano_cuerpo(request, call_next):
    if request.method in {"POST", "PATCH", "PUT"}:
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > MAX_BODY_BYTES:
                    return _respuesta_cuerpo_grande()
            except ValueError:
                pass

        # Cubre chunked/transfer-encoding: cuenta bytes reales del stream.
        recibido = 0
        oversized = False
        body_done = False
        original_receive = request.receive

        async def receive():
            nonlocal recibido, oversized, body_done
            message = await original_receive()
            if message.get("type") == "http.request":
                body = message.get("body", b"")
                recibido += len(body)
                if recibido > MAX_BODY_BYTES:
                    oversized = True
                    body_done = not message.get("more_body", False)
                    # Corta el body para que el downstream no procese datos enormes.
                    return {"type": "http.request", "body": b"", "more_body": False}
                if not message.get("more_body", False):
                    body_done = True
            return message

        request._receive = receive  # Starlette lee el body por este canal
        response = await call_next(request)
        if oversized:
            if not body_done:
                try:
                    while True:
                        msg = await original_receive()
                        if msg.get("type") != "http.request" or not msg.get(
                            "more_body", False
                        ):
                            break
                except Exception:
                    pass
            return _respuesta_cuerpo_grande()
        return response
    return await call_next(request)


@app.middleware("http")
async def agregar_cabeceras_seguridad(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.CORS_ORIGINS.split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

# Routers
app.include_router(auth.router, prefix="/api/v1")
app.include_router(asp.router, prefix="/api/v1")
app.include_router(cargo.router, prefix="/api/v1")
app.include_router(posta.router, prefix="/api/v1")
app.include_router(guardia.router, prefix="/api/v1")
app.include_router(dashboard.router, prefix="/api/v1")
app.include_router(reporte.router, prefix="/api/v1")
app.include_router(reporte_cuadro.router, prefix="/api/v1")
app.include_router(auditoria.router, prefix="/api/v1")
app.include_router(cuadro.router, prefix="/api/v1")
app.include_router(franja.router, prefix="/api/v1")
app.include_router(feriado.router, prefix="/api/v1")
app.include_router(plan.router, prefix="/api/v1")
app.include_router(guardia_cuadro.router, prefix="/api/v1")
app.include_router(incidencias_cuadro.router, prefix="/api/v1")
app.include_router(mis_guardias.router, prefix="/api/v1")
app.include_router(importacion.router, prefix="/api/v1")


@app.get("/")
async def root():
    return {
        "sistema": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "estado": "activo",
    }


@app.get("/health")
async def health(db: AsyncSession = Depends(get_db)):
    try:
        await db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "ok"}
    except Exception:
        logger.exception("Fallo en la comprobación de salud de la base de datos")
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "database": "error"},
        )