"""Configuración de las pruebas.

Las variables de entorno se definen antes de importar la aplicación porque
`app.core.config` valida la configuración al cargarse.

Hay dos grupos de pruebas:

* **Unitarias** (importación, validadores): no tocan la base de datos; usan
  dobles en memoria como `utilidades.FakeSession`.
* **De API**: levantan la aplicación completa con `TestClient` contra una base
  de datos SQLite temporal, de modo que cada prueba empieza con un esquema
  limpio y no hace falta un PostgreSQL para correr la suite.
"""

import asyncio
import os
import sys
from datetime import date
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
TESTS = Path(__file__).resolve().parent
for ruta in (str(BACKEND), str(TESTS)):
    if ruta not in sys.path:
        sys.path.insert(0, ruta)

os.environ.setdefault("SECRET_KEY", "clave-de-pruebas-suficientemente-larga-1234")
os.environ.setdefault("ADMIN_USERNAME", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "ClaveAdminPruebas123")
os.environ.setdefault("DATABASE_URL", "postgresql://usuario:clave@localhost:5432/pruebas")

import pytest  # noqa: E402
from sqlalchemy import JSON, func, select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

from utilidades import FakeSession  # noqa: E402

from app.core.database import Base, get_db  # noqa: E402
import app.models  # noqa: F401,E402  (registra todas las tablas en el metadata)
from app.core.limiter import limiter  # noqa: E402
from app.core.security import create_access_token, get_password_hash  # noqa: E402
from app.models.usuario import Usuario  # noqa: E402

# PostgreSQL guarda `franja_cuadro.dias_semana` como ARRAY; SQLite no soporta ese
# tipo. En las pruebas se sustituye por JSON, que conserva el mismo valor de
# Python (una lista de enteros) sin tocar el código de la aplicación.
Base.metadata.tables["franja_cuadro"].c.dias_semana.type = JSON()

CLAVE_ADMIN = "ClaveSegura123"


@pytest.fixture
def db():
    """Sesión falsa para las pruebas unitarias de importación."""
    return FakeSession()


async def _crear_esquema(engine) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


class BaseDeDatos:
    """Acceso directo a la base de datos de la prueba.

    La aplicación usa SQLAlchemy asíncrono, pero las pruebas se escriben en
    estilo síncrono: cada método abre su propia sesión y ejecuta el bloque con
    `asyncio.run`. Así se pueden preparar datos (usuarios, franjas...) sin pasar
    por la API.
    """

    def __init__(self, motor):
        self.motor = motor

    def ejecutar(self, fn):
        """Ejecuta `fn(sesion)` en una sesión nueva y confirma los cambios."""

        async def _run():
            async with AsyncSession(self.motor, expire_on_commit=False) as sesion:
                resultado = await fn(sesion)
                await sesion.commit()
                return resultado

        return asyncio.run(_run())

    def agregar(self, *objetos):
        """Inserta objetos y devuelve los mismos objetos con su id asignado."""

        async def _fn(sesion):
            sesion.add_all(objetos)
            return objetos

        self.ejecutar(_fn)
        return objetos[0] if len(objetos) == 1 else objetos

    def contar(self, modelo, **filtros) -> int:
        async def _contar(sesion):
            consulta = select(func.count()).select_from(modelo)
            for campo, valor in filtros.items():
                consulta = consulta.where(getattr(modelo, campo) == valor)
            return (await sesion.execute(consulta)).scalar()

        return self.ejecutar(_contar)


@pytest.fixture
def motor(tmp_path):
    """Motor SQLite en un archivo temporal, con esquema recién creado."""
    ruta = tmp_path / "pruebas.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{ruta}", poolclass=NullPool, future=True
    )
    asyncio.run(_crear_esquema(engine))
    yield engine
    asyncio.run(engine.dispose())


@pytest.fixture
def bd(motor):
    """Acceso directo a la base de datos de la prueba."""
    return BaseDeDatos(motor)


@pytest.fixture
def cliente(motor, monkeypatch):
    """Cliente HTTP de la API con la base de datos SQLite de la prueba.

    Se anula el arranque (`crear_admin_inicial`) porque usaría el motor de
    PostgreSQL configurado por `DATABASE_URL`, y se desactiva el limitador de
    peticiones para que las pruebas no choquen con el máximo por minuto.
    """
    from fastapi.testclient import TestClient

    from app.main import app

    async def _sesion_prueba():
        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            yield sesion

    async def _sin_admin(db):  # el admin se crea en cada prueba que lo necesita
        return None

    app.dependency_overrides[get_db] = _sesion_prueba
    monkeypatch.setattr("app.main.crear_admin_inicial", _sin_admin)
    monkeypatch.setattr(limiter, "enabled", False)

    with TestClient(app) as cliente_http:
        yield cliente_http

    app.dependency_overrides.clear()


@pytest.fixture(scope="session")
def hash_admin():
    """Hash de la contraseña del admin, calculado una sola vez (bcrypt es lento)."""
    return get_password_hash(CLAVE_ADMIN)


@pytest.fixture
def admin(bd, hash_admin):
    """Usuario administrador de la prueba."""
    return bd.agregar(
        Usuario(
            username="admin",
            hashed_password=hash_admin,
            rol="admin",
            activo=True,
        )
    )


@pytest.fixture
def cabeceras(admin):
    """Cabeceras con un token válido de administrador."""
    return {"Authorization": f"Bearer {create_access_token({'sub': 'admin'})}"}


@pytest.fixture
def cliente_admin(cliente, cabeceras):
    """Cliente con el token del administrador ya puesto."""
    cliente.headers.update(cabeceras)
    return cliente


# ---------------------------------------------------------------------------
# Escenarios reutilizables
# ---------------------------------------------------------------------------


from fabricas import (  # noqa: E402
    CI_MASCULINO,
    crear_asp,
    crear_cargo,
    crear_cuadro,
    crear_franja,
    crear_posta,
    crear_plan,
)


@pytest.fixture
def escenario_basico(cliente, bd):
    """Catálogo mínimo: cargo, posta con turno, ASP y cuadro."""
    cargo = crear_cargo(cliente, nombre="Enfermero", ambito="ambos")
    posta = crear_posta(cliente, nombre="Posta Central")
    turno = posta["turnos"][0]
    asp = crear_asp(cliente, cargo_id=cargo["id"])
    cuadro = crear_cuadro(cliente, cargo_id=cargo["id"], ci=CI_MASCULINO)
    return {"cargo": cargo, "posta": posta, "turno": turno, "asp": asp, "cuadro": cuadro}


@pytest.fixture
def crear_escenario(cliente, bd, hash_admin):
    """Devuelve una función que monta un plan con una guardia en la fecha dada."""

    def _crear(fecha=None):
        fecha = fecha or date.today()
        return _montar_escenario(cliente, bd, hash_admin, fecha)

    return _crear


def _montar_escenario(cliente, bd, hash_admin, fecha):
    cargo = crear_cargo(cliente, nombre="Oficial", ambito="cuadro")
    cuadro = crear_cuadro(cliente, cargo_id=cargo["id"], ci=CI_MASCULINO)
    franja = crear_franja(
        bd,
        nombre="Diurna",
        hora_inicio="08:00",
        hora_fin="20:00",
        dias_semana=[fecha.weekday()],
        sexo_permitido="masculino",
    )
    plan = crear_plan(cliente, anio=fecha.year, mes=fecha.month)
    guardia = cliente.post(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/guardias",
        json={
            "cuadro_id": cuadro["id"],
            "franja_id": franja.id,
            "fecha": fecha.isoformat(),
        },
    )
    assert guardia.status_code == 201, guardia.text
    guardia = guardia.json()

    bd.agregar(
        Usuario(
            username="cuadro.escenario",
            hashed_password=hash_admin,
            rol="cuadro",
            cuadro_id=cuadro["id"],
            activo=True,
        )
    )
    token = create_access_token({"sub": "cuadro.escenario"})
    return {
        "cargo": cargo,
        "cuadro": cuadro,
        "franja": franja,
        "plan": plan,
        "guardia": guardia,
        "cabeceras": {"Authorization": f"Bearer {token}"},
        "fecha": fecha,
    }
