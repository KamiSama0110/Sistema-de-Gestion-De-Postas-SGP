from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.limiter import limiter
from app.core.security import (
    create_access_token,
    decode_access_token,
    get_current_user,
    get_token,
    set_current_user,
)
from app.models.usuario import Usuario
from app.schemas.auth import (
    CambiarPasswordRequest,
    LoginRequest,
    LogoutRequest,
    MensajeResponse,
    RefreshRequest,
    TokenResponse,
)
from app.services.auditoria_service import registrar_evento_auth
from app.services.auth_service import (
    actualizar_ultimo_acceso,
    autenticar_usuario,
    cambiar_password,
    get_usuario_by_id,
)
from app.services.token_service import (
    crear_refresh_token,
    limpiar_access_tokens_expirados,
    obtener_usuario_id_por_token,
    revocar_access_token,
    revocar_refresh_token,
    rotar_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["Autenticación"])


@router.post("/login", response_model=TokenResponse)
@limiter.limit("5/minute")
async def login(
    request: Request,
    datos: LoginRequest,
    db: AsyncSession = Depends(get_db),
):
    usuario = await autenticar_usuario(db, datos.username, datos.password)
    if not usuario:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario o contraseña incorrectos",
        )
    set_current_user(usuario.username)
    await registrar_evento_auth(db, "login")
    await actualizar_ultimo_acceso(db, usuario)
    refresh_token = await crear_refresh_token(db, usuario.id)
    access_token = create_access_token(
        data={"sub": usuario.username, "ver": usuario.sesion_version}
    )
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenResponse)
@limiter.limit("10/minute")
async def refresh(
    request: Request,
    datos: RefreshRequest,
    db: AsyncSession = Depends(get_db),
):
    usuario_id = await obtener_usuario_id_por_token(db, datos.refresh_token)
    if usuario_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="La sesión expiró. Inicie sesión de nuevo",
        )
    usuario = await get_usuario_by_id(db, usuario_id)
    if not usuario or not usuario.puede_autenticarse():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario no encontrado o inactivo",
        )
    nuevo_refresh, _ = await rotar_refresh_token(db, datos.refresh_token)
    set_current_user(usuario.username)
    await registrar_evento_auth(db, "refresh_token")
    await db.commit()
    access_token = create_access_token(
        data={"sub": usuario.username, "ver": usuario.sesion_version}
    )
    return TokenResponse(access_token=access_token, refresh_token=nuevo_refresh)


@router.post("/logout", response_model=MensajeResponse)
async def logout(
    datos: LogoutRequest | None = None,
    usuario: Usuario = Depends(get_current_user),
    token: str = Depends(get_token),
    db: AsyncSession = Depends(get_db),
):
    payload = decode_access_token(token)
    if payload:
        jti = payload.get("jti", "")
        exp = payload.get("exp")
        expires_at = (
            datetime.fromtimestamp(exp, tz=timezone.utc).replace(tzinfo=None)
            if exp is not None
            else datetime.now(timezone.utc).replace(tzinfo=None)
        )
        await revocar_access_token(db, jti, expires_at)
    if datos and datos.refresh_token:
        estado = await revocar_refresh_token(
            db, datos.refresh_token, usuario_id=usuario.id
        )
        if estado == "forbidden":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No puede cerrar una sesión que no le pertenece",
            )
    await limpiar_access_tokens_expirados(db)
    await registrar_evento_auth(db, "logout")
    await db.commit()
    return MensajeResponse(mensaje="Sesión cerrada correctamente")


@router.patch("/cambiar-contrasena", response_model=MensajeResponse)
async def cambiar_contrasena(
    datos: CambiarPasswordRequest,
    usuario: Usuario = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await cambiar_password(db, usuario, datos.password_actual, datos.password_nueva)
    await registrar_evento_auth(db, "cambiar_password")
    await db.commit()
    return MensajeResponse(mensaje="Contraseña actualizada correctamente")


@router.get("/me")
async def get_me(
    usuario: Usuario = Depends(get_current_user),
):
    response = {
        "id": usuario.id,
        "username": usuario.username,
        "rol": usuario.rol,
        "cuadro_id": usuario.cuadro_id,
        "activo": usuario.activo,
        "ultimo_acceso": usuario.ultimo_acceso,
    }

    if usuario.rol == "cuadro" and usuario.cuadro:
        response["cuadro"] = {
            "id": usuario.cuadro.id,
            "nombre": usuario.cuadro.nombre,
            "apellidos": usuario.cuadro.apellidos,
            "sexo": usuario.cuadro.sexo.value,
            "cargo_id": usuario.cuadro.cargo_id,
            # Se mantiene el texto por compatibilidad con clientes actuales.
            "cargo": usuario.cuadro.cargo,
            "area": usuario.cuadro.area,
        }

    return response