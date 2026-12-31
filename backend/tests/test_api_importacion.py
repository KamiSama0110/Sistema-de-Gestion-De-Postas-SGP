"""Pruebas de los endpoints de importación (sin base de datos real)."""

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from io import BytesIO

from app.core.database import get_db
from app.core.security import require_admin
from app.main import app
from app.models.usuario import Usuario
from app.schemas.importacion import TipoImportacion
from app.services import importacion_service as servicio
from app.services.importacion.base import Cargos
from utilidades import FakeSession, construir_excel

from test_importacion import fila_asp


TIPO_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def cliente(monkeypatch):
    db = FakeSession()

    async def cargos(sesion, tipo):
        return Cargos(compatibles={"oficial de guardia": (1, "Oficial de guardia")})

    async def ci(sesion, tipo):
        return {}

    async def nombres(sesion):
        return set()

    async def cargos_existentes(sesion):
        return {"jefe de turno": ("Jefe de turno", "ambos")}

    async def postas(sesion):
        return {"posta central": (1, "Posta Central", True)}

    async def turnos(sesion):
        return set()

    monkeypatch.setattr(servicio, "_cargos_por_ambito", cargos)
    monkeypatch.setattr(servicio, "_ci_existentes", ci)
    monkeypatch.setattr(servicio, "_nombres_existentes", nombres)
    monkeypatch.setattr(servicio, "_cargos_existentes", cargos_existentes)
    monkeypatch.setattr(servicio, "_postas_por_nombre", postas)
    monkeypatch.setattr(servicio, "_turnos_por_posta", turnos)

    async def sesion():
        yield db

    app.dependency_overrides[get_db] = sesion
    app.dependency_overrides[require_admin] = lambda: Usuario(
        id=1, username="admin", hashed_password="x", rol="admin"
    )
    with TestClient(app) as cliente:
        cliente.sesion = db
        yield cliente
    app.dependency_overrides.clear()


def test_plantilla_por_http(cliente):
    respuesta = cliente.get("/api/v1/importaciones/asp/plantilla")
    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"] == TIPO_XLSX
    assert "plantilla_asp.xlsx" in respuesta.headers["content-disposition"]
    libro = load_workbook(BytesIO(respuesta.content))
    assert libro.sheetnames[0] == "ASP"


@pytest.mark.parametrize(
    "tipo,hoja,nombre",
    [
        ("cargos", "Cargos", "plantilla_cargos.xlsx"),
        ("postas", "Postas", "plantilla_postas.xlsx"),
        ("turnos", "Turnos", "plantilla_turnos.xlsx"),
    ],
)
def test_plantillas_de_catalogos_por_http(cliente, tipo, hoja, nombre):
    respuesta = cliente.get(f"/api/v1/importaciones/{tipo}/plantilla")
    assert respuesta.status_code == 200, respuesta.text
    assert nombre in respuesta.headers["content-disposition"]
    libro = load_workbook(BytesIO(respuesta.content))
    assert libro.sheetnames[0] == hoja


def test_tipo_desconocido_da_422(cliente):
    assert cliente.get("/api/v1/importaciones/guardias/plantilla").status_code == 422


def test_flujo_completo_validar_confirmar_errores(cliente):
    contenido = construir_excel(
        TipoImportacion.asp,
        [fila_asp(), fila_asp(ci="90010132346", nombre="Otra", cargo="Inexistente")],
    )
    archivos = {
        "archivo": ("personal.xlsx", contenido, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    }

    previa = cliente.post("/api/v1/importaciones/asp/validar", files=archivos)
    assert previa.status_code == 200, previa.text
    datos = previa.json()
    assert datos["nuevas"] == 1
    assert datos["con_error"] == 1
    errores = [fila for fila in datos["filas"] if fila["estado"] == "error"]
    assert errores[0]["valores"]["ci"] == "90010132346"

    confirmacion = cliente.post("/api/v1/importaciones/asp/confirmar", files=archivos)
    assert confirmacion.status_code == 200, confirmacion.text
    resumen = confirmacion.json()
    assert resumen["creados"] == 1
    assert resumen["con_error"] == 1
    assert cliente.sesion.commits == 1

    descarga = cliente.post(
        "/api/v1/importaciones/asp/errores",
        json={"filas": resumen["filas_error"]},
    )
    assert descarga.status_code == 200
    assert descarga.headers["content-type"] == TIPO_XLSX
    libro = load_workbook(BytesIO(descarga.content))
    assert libro["Errores"]["B2"].value


def test_archivo_invalido_da_400_con_mensaje(cliente):
    respuesta = cliente.post(
        "/api/v1/importaciones/asp/validar",
        files={"archivo": ("datos.xls", b"contenido", "application/vnd.ms-excel")},
    )
    assert respuesta.status_code == 400
    assert "xlsx" in respuesta.json()["detail"]


def test_sin_archivo_da_422(cliente):
    assert cliente.post("/api/v1/importaciones/asp/validar").status_code == 422
