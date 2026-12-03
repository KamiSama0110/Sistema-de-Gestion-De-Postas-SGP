"""Pruebas de humo de la infraestructura: salud, raíz y autenticación básica."""

from app.models.cargo import Cargo


def test_health(cliente):
    respuesta = cliente.get("/health")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"status": "ok"}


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
