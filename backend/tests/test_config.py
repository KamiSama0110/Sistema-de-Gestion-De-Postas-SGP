"""Pruebas de configuración de seguridad."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def _settings(**kwargs):
    base = {
        "SECRET_KEY": "clave-de-pruebas-suficientemente-larga-1234",
        "ADMIN_USERNAME": "admin",
        "ADMIN_PASSWORD": "ClaveSeguraCI123",
        "DEBUG": False,
    }
    base.update(kwargs)
    return Settings(_env_file=None, **base)


def test_contrasena_demo_rechazada_en_produccion():
    with pytest.raises((ValidationError, ValueError)):
        _settings(ADMIN_PASSWORD="admin1234", DEBUG=False)


def test_contrasena_demo_permitida_en_debug_con_advertencia(caplog):
    with caplog.at_level("WARNING"):
        config = _settings(ADMIN_PASSWORD="admin1234", DEBUG=True)

    assert config.ADMIN_PASSWORD == "admin1234"
    assert any("demostración" in mensaje.lower() for mensaje in caplog.messages)


def test_contrasena_fuerte_permitida_en_produccion():
    config = _settings(ADMIN_PASSWORD="ClaveSeguraCI123", DEBUG=False)
    assert config.ADMIN_PASSWORD == "ClaveSeguraCI123"


def test_contrasena_demo_no_distingue_mayusculas():
    with pytest.raises((ValidationError, ValueError)):
        _settings(ADMIN_PASSWORD="Admin1234", DEBUG=False)
