"""Configuración de las pruebas.

Las variables de entorno se definen antes de importar la aplicación porque
`app.core.config` valida la configuración al cargarse. No se abre ninguna
conexión: las pruebas de importación sustituyen las consultas a la base de
datos por datos en memoria.
"""

import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
TESTS = Path(__file__).resolve().parent
for ruta in (str(BACKEND), str(TESTS)):
    if ruta not in sys.path:
        sys.path.insert(0, ruta)

os.environ.setdefault("SECRET_KEY", "clave-de-pruebas-suficientemente-larga-1234")
os.environ.setdefault("ADMIN_USERNAME", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "admin12345")
os.environ.setdefault("DATABASE_URL", "postgresql://usuario:clave@localhost:5432/pruebas")

import pytest  # noqa: E402

from utilidades import FakeSession  # noqa: E402


@pytest.fixture
def db():
    return FakeSession()
