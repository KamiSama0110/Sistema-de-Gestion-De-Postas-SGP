"""Pruebas de los reportes de ASP (``/reportes``) y de cuadros (``/reportes-cuadros``).

Se comprueba el contrato de cada endpoint (periodo, filtros, validaciones de
rango) con datos mínimos, sin replicar los cálculos internos del servicio.
"""

from datetime import date, timedelta

import pytest


HOY = date.today()
DESDE = (HOY - timedelta(days=7)).isoformat()
HASTA = HOY.isoformat()


def _periodo(**extras):
    params = {"fecha_desde": DESDE, "fecha_hasta": HASTA}
    params.update(extras)
    return params


# ---------------------------------------------------------------------------
# Reportes de ASP
# ---------------------------------------------------------------------------


def test_reportes_requieren_autenticacion(cliente):
    assert cliente.get("/api/v1/reportes/cobertura", params=_periodo()).status_code == 401
    assert (
        cliente.get("/api/v1/reportes-cuadros/cumplimiento", params={"anio": 2026, "mes": 1}).status_code
        == 401
    )


def test_cobertura_vacia(cliente_admin, cabeceras):
    respuesta = cliente_admin.get(
        "/api/v1/reportes/cobertura", params=_periodo(), headers=cabeceras
    )
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["fecha_desde"] == DESDE
    assert cuerpo["fecha_hasta"] == HASTA
    assert cuerpo["total_planificadas"] == 0
    assert cuerpo["total_cerradas"] == 0
    assert cuerpo["cobertura_general"] is None
    assert cuerpo["por_posta"] == []


def test_cobertura_con_guardia_finalizada(
    cliente_admin, cabeceras, escenario_basico
):
    asp = escenario_basico["asp"]
    posta = escenario_basico["posta"]
    turno = escenario_basico["turno"]

    alta = cliente_admin.post(
        "/api/v1/guardias",
        json={
            "asp_id": asp["id"],
            "turno_posta_id": turno["id"],
            "fecha": HOY.isoformat(),
        },
        headers=cabeceras,
    )
    assert alta.status_code == 201, alta.text
    guardia = alta.json()

    assert (
        cliente_admin.patch(
            f"/api/v1/guardias/{guardia['id']}/confirmar-llegada",
            json={"hora_llegada": f"{HOY.isoformat()}T08:00:00"},
            headers=cabeceras,
        ).status_code
        == 200
    )
    novedad = cliente_admin.post(
        f"/api/v1/guardias/{guardia['id']}/novedades",
        json={
            "tipo": "entrega_recepcion",
            "severidad": "baja",
            "descripcion": "Sin novedades",
        },
        headers=cabeceras,
    )
    assert novedad.status_code == 201, novedad.text

    assert (
        cliente_admin.patch(
            f"/api/v1/guardias/{guardia['id']}/finalizar",
            json={"hora_fin_real": f"{HOY.isoformat()}T20:00:00"},
            headers=cabeceras,
        ).status_code
        == 200
    )

    cuerpo = cliente_admin.get(
        "/api/v1/reportes/cobertura", params=_periodo(), headers=cabeceras
    ).json()
    assert cuerpo["total_planificadas"] == 1
    assert cuerpo["total_finalizadas"] == 1
    assert cuerpo["total_ausentes"] == 0
    assert cuerpo["cobertura_general"] == pytest.approx(100.0)
    assert len(cuerpo["por_posta"]) == 1
    assert cuerpo["por_posta"][0]["posta_nombre"] == posta["nombre"]


def test_ausentismo_vacio(cliente_admin, cabeceras):
    cuerpo = cliente_admin.get(
        "/api/v1/reportes/ausentismo", params=_periodo(), headers=cabeceras
    ).json()
    assert cuerpo["total_planificadas"] == 0
    assert cuerpo["total_ausencias"] == 0
    assert cuerpo["porcentaje_ausentismo"] is None
    assert cuerpo["por_asp"] == []


def test_horas_asp_vacio(cliente_admin, cabeceras):
    cuerpo = cliente_admin.get(
        "/api/v1/reportes/horas-asp", params=_periodo(), headers=cabeceras
    ).json()
    assert cuerpo["por_asp"] == []


def test_incidencias_vacio(cliente_admin, cabeceras):
    cuerpo = cliente_admin.get(
        "/api/v1/reportes/incidencias", params=_periodo(), headers=cabeceras
    ).json()
    assert cuerpo["total_incidencias"] == 0


def test_incidencias_excluye_guardias_canceladas(cliente_admin, cabeceras, escenario_basico, bd):
    from sqlalchemy import select

    from app.models.enums import EstadoGuardiaEnum
    from app.models.guardia import Guardia

    asp = escenario_basico["asp"]
    turno = escenario_basico["turno"]
    fecha = "2026-05-13"
    g = cliente_admin.post(
        "/api/v1/guardias",
        json={"asp_id": asp["id"], "turno_posta_id": turno["id"], "fecha": fecha},
        headers=cabeceras,
    )
    assert g.status_code == 201, g.text
    guardia = g.json()

    confirmar = cliente_admin.patch(
        f"/api/v1/guardias/{guardia['id']}/confirmar-llegada",
        json={"hora_llegada": f"{fecha}T08:00:00"},
        headers=cabeceras,
    )
    assert confirmar.status_code == 200, confirmar.text

    novedad = cliente_admin.post(
        f"/api/v1/guardias/{guardia['id']}/novedades",
        json={"tipo": "incidente", "descripcion": "Algo pasó", "severidad": "alta"},
        headers=cabeceras,
    )
    assert novedad.status_code == 201, novedad.text

    # La API no cancela guardias activas; se fuerza el estado para cubrir datos históricos.
    async def _cancelar(sesion):
        gdb = (await sesion.execute(select(Guardia).where(Guardia.id == guardia["id"]))).scalar_one()
        gdb.estado = EstadoGuardiaEnum.cancelada

    bd.ejecutar(_cancelar)

    cuerpo = cliente_admin.get(
        "/api/v1/reportes/incidencias",
        params={"fecha_desde": "2026-05-01", "fecha_hasta": "2026-05-31"},
        headers=cabeceras,
    )
    assert cuerpo.status_code == 200, cuerpo.text
    datos = cuerpo.json()
    assert datos["total_incidencias"] == 0
    assert datos["items"] == []


def test_tardanzas_vacio(cliente_admin, cabeceras):
    cuerpo = cliente_admin.get(
        "/api/v1/reportes/tardanzas", params=_periodo(), headers=cabeceras
    ).json()
    assert cuerpo["total_guardias"] == 0
    assert cuerpo["total_tardanzas"] == 0
    assert cuerpo["por_asp"] == []


def test_periodo_invalido_en_reportes(cliente_admin, cabeceras):
    respuesta = cliente_admin.get(
        "/api/v1/reportes/cobertura",
        params={"fecha_desde": HASTA, "fecha_hasta": DESDE},
        headers=cabeceras,
    )
    assert respuesta.status_code == 422
    assert "posterior" in respuesta.json()["detail"]


def test_periodo_es_obligatorio(cliente_admin, cabeceras):
    assert cliente_admin.get("/api/v1/reportes/cobertura", headers=cabeceras).status_code == 422


# ---------------------------------------------------------------------------
# Reportes de cuadros
# ---------------------------------------------------------------------------


def test_cumplimiento_de_cuadros_sin_plan(cliente_admin, cabeceras):
    respuesta = cliente_admin.get(
        "/api/v1/reportes-cuadros/cumplimiento",
        params={"anio": HOY.year, "mes": HOY.month},
        headers=cabeceras,
    )
    assert respuesta.status_code == 404
    assert "plan" in respuesta.json()["detail"].lower()


def test_cumplimiento_de_cuadros_con_plan(cliente_admin, cabeceras, crear_escenario):
    escenario = crear_escenario()
    cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{escenario['plan']['id']}/enviar",
        headers=cabeceras,
    )
    cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{escenario['plan']['id']}/aprobar",
        json={},
        headers=cabeceras,
    )

    respuesta = cliente_admin.get(
        "/api/v1/reportes-cuadros/cumplimiento",
        params={"anio": escenario["fecha"].year, "mes": escenario["fecha"].month},
        headers=cabeceras,
    )
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["anio"] == escenario["fecha"].year


def test_cumplimiento_valida_mes(cliente_admin, cabeceras):
    respuesta = cliente_admin.get(
        "/api/v1/reportes-cuadros/cumplimiento",
        params={"anio": HOY.year, "mes": 13},
        headers=cabeceras,
    )
    assert respuesta.status_code == 422


def test_dias_sin_cubrir_sin_plan(cliente_admin, cabeceras):
    respuesta = cliente_admin.get(
        "/api/v1/reportes-cuadros/dias-sin-cubrir",
        params={"anio": HOY.year, "mes": HOY.month},
        headers=cabeceras,
    )
    assert respuesta.status_code == 404


def test_dias_sin_cubrir_con_plan(cliente_admin, cabeceras, crear_escenario):
    escenario = crear_escenario()
    respuesta = cliente_admin.get(
        "/api/v1/reportes-cuadros/dias-sin-cubrir",
        params={"anio": escenario["fecha"].year, "mes": escenario["fecha"].month},
        headers=cabeceras,
    )
    assert respuesta.status_code == 200, respuesta.text


def test_guardias_por_cuadro_vacio(cliente_admin, cabeceras):
    respuesta = cliente_admin.get(
        "/api/v1/reportes-cuadros/guardias-por-cuadro",
        params=_periodo(),
        headers=cabeceras,
    )
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["fecha_desde"] == DESDE
    assert isinstance(cuerpo.get("por_cuadro", cuerpo.get("items", [])), list)


def test_incidencias_de_cuadro_con_paginacion(cliente_admin, cabeceras):
    respuesta = cliente_admin.get(
        "/api/v1/reportes-cuadros/incidencias",
        params=_periodo(page=1, size=10),
        headers=cabeceras,
    )
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()
    assert cuerpo["fecha_desde"] == DESDE
    assert cuerpo["items"] == []
    assert cuerpo["page"] == 1


def test_reporte_cuadros_rechaza_rango_largo(cliente_admin, cabeceras):
    respuesta = cliente_admin.get(
        "/api/v1/reportes-cuadros/guardias-por-cuadro",
        params={
            "fecha_desde": "2025-01-01",
            "fecha_hasta": HOY.isoformat(),
        },
        headers=cabeceras,
    )
    assert respuesta.status_code == 400
    assert "rango" in respuesta.json()["detail"].lower()


def test_reporte_cuadros_rechaza_periodo_invertido(cliente_admin, cabeceras):
    respuesta = cliente_admin.get(
        "/api/v1/reportes-cuadros/guardias-por-cuadro",
        params={"fecha_desde": HASTA, "fecha_hasta": DESDE},
        headers=cabeceras,
    )
    assert respuesta.status_code == 400


def test_incumplimientos_vacio(cliente_admin, cabeceras):
    respuesta = cliente_admin.get(
        "/api/v1/reportes-cuadros/incumplimientos",
        params=_periodo(),
        headers=cabeceras,
    )
    assert respuesta.status_code == 200, respuesta.text
