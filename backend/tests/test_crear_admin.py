"""Pruebas del bootstrap explícito del administrador."""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import verify_password
from app.models.usuario import Usuario
from crear_admin import asegurar_admin, construir_parser


def test_crea_admin_si_no_existe(motor):
    async def _run():
        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            accion = await asegurar_admin(
                sesion,
                username="admin",
                password="ClaveSeguraCI123",
                reset_password=False,
            )
            assert accion == "created"

        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            usuario = (await sesion.execute(select(Usuario).where(Usuario.username == "admin"))).scalar_one()
            assert usuario.rol == "admin"
            assert usuario.activo is True
            assert verify_password("ClaveSeguraCI123", usuario.hashed_password)

    asyncio.run(_run())


def test_no_pisa_admin_existente_sin_flag(motor):
    async def _run():
        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            await asegurar_admin(sesion, username="admin", password="ClaveOriginal123", reset_password=False)

        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            accion = await asegurar_admin(
                sesion,
                username="admin",
                password="ClaveNueva12345",
                reset_password=False,
            )
            assert accion == "unchanged"

        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            usuario = (await sesion.execute(select(Usuario).where(Usuario.username == "admin"))).scalar_one()
            assert verify_password("ClaveOriginal123", usuario.hashed_password)
            assert not verify_password("ClaveNueva12345", usuario.hashed_password)

    asyncio.run(_run())


def test_reset_password_actualiza_admin_existente(motor):
    async def _run():
        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            await asegurar_admin(sesion, username="admin", password="ClaveOriginal123", reset_password=False)

        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            accion = await asegurar_admin(
                sesion,
                username="admin",
                password="ClaveNueva12345",
                reset_password=True,
            )
            assert accion == "updated"

        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            usuario = (await sesion.execute(select(Usuario).where(Usuario.username == "admin"))).scalar_one()
            assert verify_password("ClaveNueva12345", usuario.hashed_password)
            assert usuario.activo is True
            assert usuario.rol == "admin"

    asyncio.run(_run())


def test_reset_password_revoca_refresh_tokens(motor):
    async def _run():
        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            await asegurar_admin(sesion, username="admin", password="ClaveOriginal123")
            usuario = (
                await sesion.execute(select(Usuario).where(Usuario.username == "admin"))
            ).scalar_one()
            from app.services.token_service import crear_refresh_token

            refresh = await crear_refresh_token(sesion, usuario.id)

        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            await asegurar_admin(
                sesion,
                username="admin",
                password="ClaveNueva12345",
                reset_password=True,
            )

        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            from app.services.token_service import obtener_usuario_id_por_token

            assert await obtener_usuario_id_por_token(sesion, refresh) is None
            usuario = (
                await sesion.execute(select(Usuario).where(Usuario.username == "admin"))
            ).scalar_one()
            assert usuario.sesion_version == 1

    asyncio.run(_run())


def test_parser_reset_password():
    parser = construir_parser()
    assert parser.parse_args([]).reset_password is False
    assert parser.parse_args(["--reset-password"]).reset_password is True
