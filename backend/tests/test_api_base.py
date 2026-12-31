"""Pruebas de humo de la infraestructura: salud, raíz y autenticación básica."""

from app.models.cargo import Cargo


def test_health(cliente):
    respuesta = cliente.get("/health")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"status": "ok", "database": "ok"}


def test_health_devuelve_503_si_falla_la_bd(cliente):
    from app.core.database import get_db
    from app.main import app

    class SesionConFallo:
        async def execute(self, *_args, **_kwargs):
            raise RuntimeError("bd no disponible")

    async def _sesion_fallida():
        yield SesionConFallo()

    original = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _sesion_fallida
    try:
        respuesta = cliente.get("/health")
    finally:
        if original is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = original

    assert respuesta.status_code == 503
    assert respuesta.json() == {"status": "degraded", "database": "error"}


def test_raiz(cliente):
    respuesta = cliente.get("/")
    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "activo"


def test_sin_token_devuelve_401(cliente):
    respuesta = cliente.get("/api/v1/asp")
    assert respuesta.status_code == 401


def test_admin_puede_listar(cliente_admin):
    respuesta = cliente_admin.get("/api/v1/asp")
    assert respuesta.status_code == 200
    assert respuesta.json()["total"] == 0


def test_cargo_creado_directo_en_bd(cliente_admin, bd):
    bd.agregar(Cargo(nombre="Enfermero", ambito="ambos", activo=True))
    respuesta = cliente_admin.get("/api/v1/cargos")
    assert respuesta.status_code == 200
    assert respuesta.json()["total"] == 1


def test_cabeceras_seguridad_presentes(cliente):
    respuesta = cliente.get("/health")
    assert respuesta.headers["X-Content-Type-Options"] == "nosniff"
    assert respuesta.headers["X-Frame-Options"] == "DENY"
    assert respuesta.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert respuesta.headers["Permissions-Policy"] == "camera=(), microphone=(), geolocation=()"
