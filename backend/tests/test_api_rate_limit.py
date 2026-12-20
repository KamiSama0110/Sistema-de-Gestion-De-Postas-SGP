"""Pruebas de rate limit y rotación de refresh tokens."""

from types import SimpleNamespace

from conftest import CLAVE_ADMIN
from app.core.config import settings
from app.core.limiter import limiter, obtener_clave_limite


def _login(cliente, username="admin", password=CLAVE_ADMIN):
    return cliente.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )


def _activar_limite(monkeypatch):
    monkeypatch.setattr(limiter, "enabled", True)
    limiter.reset()


def _desactivar_limite():
    limiter.reset()


def test_clave_de_limite_es_configurable(monkeypatch):
    peticion = SimpleNamespace(
        headers={"x-forwarded-for": "203.0.113.7"},
        client=SimpleNamespace(host="127.0.0.1"),
    )

    monkeypatch.setattr(settings, "RATE_LIMIT_KEY_FUNC", "remote_address")
    assert obtener_clave_limite(peticion) == "127.0.0.1"

    monkeypatch.setattr(settings, "RATE_LIMIT_KEY_FUNC", "x_forwarded_for")
    assert obtener_clave_limite(peticion) == "203.0.113.7"


def test_login_bloquea_al_superar_el_limite(cliente, admin, monkeypatch):
    _activar_limite(monkeypatch)
    try:
        for _ in range(5):
            respuesta = _login(cliente, password="clave-incorrecta")
            assert respuesta.status_code != 429

        bloqueada = _login(cliente, password="clave-incorrecta")
        assert bloqueada.status_code == 429
        assert (
            bloqueada.json()["detail"]
            == "Demasiados intentos. Espere un momento e intente de nuevo"
        )
    finally:
        _desactivar_limite()


def test_refresh_bloquea_al_superar_el_limite(cliente, admin, monkeypatch):
    _activar_limite(monkeypatch)
    try:
        for _ in range(10):
            respuesta = cliente.post(
                "/api/v1/auth/refresh", json={"refresh_token": "token-inventado"}
            )
            assert respuesta.status_code != 429

        bloqueada = cliente.post(
            "/api/v1/auth/refresh", json={"refresh_token": "token-inventado"}
        )
        assert bloqueada.status_code == 429
        assert (
            bloqueada.json()["detail"]
            == "Demasiados intentos. Espere un momento e intente de nuevo"
        )
    finally:
        _desactivar_limite()


def test_rotacion_invalida_el_refresh_anterior(cliente, admin):
    tokens = _login(cliente).json()

    respuesta = cliente.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert respuesta.status_code == 200
    nuevos = respuesta.json()
    assert nuevos["refresh_token"] != tokens["refresh_token"]
    assert nuevos["access_token"]

    viejo = cliente.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert viejo.status_code == 401


def test_limitador_desactivado_en_resto_de_suite(cliente, admin, monkeypatch):
    original = limiter.enabled
    _activar_limite(monkeypatch)
    try:
        assert limiter.enabled is True
    finally:
        _desactivar_limite()

    # monkeypatch restaura el valor original al salir de la prueba
    monkeypatch.setattr(limiter, "enabled", original)
    assert limiter.enabled is original
