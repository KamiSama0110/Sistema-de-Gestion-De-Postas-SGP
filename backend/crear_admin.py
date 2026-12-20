"""
Crea el usuario administrador inicial de forma explícita.

Uso:
    cd backend
    python crear_admin.py                 # crea si no existe
    python crear_admin.py --reset-password  # crea si no existe; si existe, actualiza la contraseña

Lee ADMIN_USERNAME y ADMIN_PASSWORD desde la configuración (.env / variables de entorno).
No se ejecuta automáticamente al arrancar el servidor.
"""

import argparse
import asyncio
import sys
from pathlib import Path

# Permite ejecutar `python crear_admin.py` desde el directorio backend.
BACKEND = Path(__file__).resolve().parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.database import AsyncSessionLocal  # noqa: E402
from app.core.security import get_password_hash  # noqa: E402
from app.models.usuario import Usuario  # noqa: E402
from app.services.token_service import invalidar_sesiones_usuario  # noqa: E402
import app.models  # noqa: F401,E402  (registra modelos)


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Crear o sincronizar el usuario administrador.")
    parser.add_argument(
        "--reset-password",
        action="store_true",
        help="Si el usuario ya existe, actualiza su contraseña con ADMIN_PASSWORD del entorno.",
    )
    return parser


async def asegurar_admin(
    db: AsyncSession,
    *,
    username: str,
    password: str,
    reset_password: bool = False,
) -> str:
    """Crea o sincroniza el admin. Devuelve una acción: created|unchanged|updated."""
    result = await db.execute(select(Usuario).where(Usuario.username == username))
    usuario = result.scalar_one_or_none()

    if usuario is None:
        db.add(
            Usuario(
                username=username,
                hashed_password=get_password_hash(password),
                activo=True,
                rol="admin",
            )
        )
        await db.commit()
        return "created"

    if not reset_password:
        return "unchanged"

    usuario.hashed_password = get_password_hash(password)
    usuario.activo = True
    usuario.rol = "admin"
    await invalidar_sesiones_usuario(db, usuario)
    await db.commit()
    return "updated"


async def crear_admin(reset_password: bool = False) -> int:
    async with AsyncSessionLocal() as db:
        accion = await asegurar_admin(
            db,
            username=settings.ADMIN_USERNAME,
            password=settings.ADMIN_PASSWORD,
            reset_password=reset_password,
        )

    if accion == "created":
        print(f"Usuario administrador '{settings.ADMIN_USERNAME}' creado.")
    elif accion == "updated":
        print(f"Contraseña actualizada para '{settings.ADMIN_USERNAME}'.")
    else:
        print(
            f"El usuario '{settings.ADMIN_USERNAME}' ya existe. "
            "No se hicieron cambios (usa --reset-password para actualizar la contraseña)."
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = construir_parser().parse_args(argv)
    try:
        return asyncio.run(crear_admin(reset_password=args.reset_password))
    except Exception as exc:
        print(f"Error creando/sincronizando el administrador: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
