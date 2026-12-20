from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import generate_refresh_token, hash_refresh_token
from app.models.access_token_revocado import AccessTokenRevocado
from app.models.refresh_token import RefreshToken
from app.models.usuario import Usuario


def _ahora_utc() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _expiracion() -> datetime:
    return _ahora_utc() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)


async def crear_refresh_token(db: AsyncSession, usuario_id: int) -> str:
    raw = generate_refresh_token()
    db.add(
        RefreshToken(
            usuario_id=usuario_id,
            token_hash=hash_refresh_token(raw),
            expires_at=_expiracion(),
        )
    )
    await db.commit()
    return raw


async def obtener_usuario_id_por_token(
    db: AsyncSession, refresh_raw: str
) -> int | None:
    if not refresh_raw:
        return None
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_refresh_token(refresh_raw)
        )
    )
    token = result.scalar_one_or_none()
    if not token or token.revocado_en is not None or token.expires_at < _ahora_utc():
        return None
    return token.usuario_id


async def rotar_refresh_token(db: AsyncSession, refresh_raw: str) -> tuple[str, int]:
    if not refresh_raw:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="La sesión expiró. Inicie sesión de nuevo",
        )
    token_hash = hash_refresh_token(refresh_raw)
    now = _ahora_utc()
    result = await db.execute(
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
    )
    token = result.scalar_one_or_none()
    if not token or token.revocado_en is not None or token.expires_at < now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="La sesión expiró. Inicie sesión de nuevo",
        )
    token.revocado_en = now
    nuevo_raw = generate_refresh_token()
    db.add(
        RefreshToken(
            usuario_id=token.usuario_id,
            token_hash=hash_refresh_token(nuevo_raw),
            expires_at=_expiracion(),
        )
    )
    await db.commit()
    return nuevo_raw, token.usuario_id


async def revocar_refresh_token(
    db: AsyncSession, refresh_raw: str | None, usuario_id: int | None = None
) -> str:
    """Revoca un refresh token.

    Devuelve 'ok' si se revocó o ya no existía, y 'forbidden' si pertenece a otro usuario.
    """
    if not refresh_raw:
        return "ok"
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_refresh_token(refresh_raw)
        )
    )
    token = result.scalar_one_or_none()
    if token is None:
        return "ok"
    if usuario_id is not None and token.usuario_id != usuario_id:
        return "forbidden"
    if token.revocado_en is None:
        token.revocado_en = _ahora_utc()
        await db.commit()
    return "ok"


async def invalidar_sesiones_usuario(db: AsyncSession, usuario: Usuario) -> None:
    """Cierra las sesiones previas al cambiar credenciales (sin confirmar)."""
    usuario.sesion_version += 1
    await db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.usuario_id == usuario.id,
            RefreshToken.revocado_en.is_(None),
        )
        .values(revocado_en=_ahora_utc())
    )


async def revocar_access_token(db: AsyncSession, jti: str, expires_at: datetime) -> None:
    if not jti:
        return
    existente = await db.execute(
        select(AccessTokenRevocado.id).where(AccessTokenRevocado.jti == jti)
    )
    if existente.scalar_one_or_none() is None:
        db.add(AccessTokenRevocado(jti=jti, expires_at=expires_at))


async def access_token_revocado(db: AsyncSession, jti: str) -> bool:
    if not jti:
        return False
    result = await db.execute(
        select(AccessTokenRevocado.id).where(AccessTokenRevocado.jti == jti)
    )
    return result.scalar_one_or_none() is not None


async def limpiar_access_tokens_expirados(db: AsyncSession) -> int:
    result = await db.execute(
        delete(AccessTokenRevocado).where(AccessTokenRevocado.expires_at < _ahora_utc())
    )
    return int(result.rowcount or 0)
