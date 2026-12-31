"""Pruebas del panel principal (``/api/v1/dashboard/resumen``).

El dashboard agrega datos de ASP y de cuadros; estas pruebas cubren el caso
vacío, los contadores con datos reales y el control de acceso.
"""

from datetime import date

from app.core.security import create_access_token

def test_resumen_requiere_autenticacion(cliente):
    respuesta = cliente.get("/api/v1/dashboard/resumen")
    assert respuesta.status_code == 401


def test_resumen_rechaza_rol_cuadro(cliente_admin, bd, hash_admin, escenario_basico):
    from app.models.usuario import Usuario

    bd.agregar(
        Usuario(
            username="cuadro.dash",
            hashed_password=hash_admin,
            rol="cuadro",
            cuadro_id=escenario_basico["cuadro"]["id"],
            activo=True,
        )
    )
    token = create_access_token({"sub": "cuadro.dash"})
    respuesta = cliente_admin.get(
        "/api/v1/dashboard/resumen",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert respuesta.status_code == 403


def test_resumen_vacio(cliente_admin, cabeceras):
    respuesta = cliente_admin.get("/api/v1/dashboard/resumen", headers=cabeceras)
    assert respuesta.status_code == 200, respuesta.text
    cuerpo = respuesta.json()

    assert cuerpo["fecha"] == date.today().isoformat()
    assert cuerpo["asp"]["asp_activos"] == 0
    assert cuerpo["asp"]["asp_registrados"] == 0
    assert cuerpo["asp"]["postas_activas"] == 0
    assert cuerpo["asp"]["hoy_total"] == 0
    assert cuerpo["asp"]["guardias_hoy"] == []
    assert cuerpo["cuadros"]["guardias_hoy"] == []
    assert cuerpo["cuadros"]["slots_hoy_sin_cubrir"] == []
    assert cuerpo["tendencia"] == [] or isinstance(cuerpo["tendencia"], list)


def test_resumen_cuenta_asp_y_cuadros(cliente_admin, cabeceras, escenario_basico):
    cuerpo = cliente_admin.get(
        "/api/v1/dashboard/resumen", headers=cabeceras
    ).json()

    assert cuerpo["asp"]["asp_activos"] >= 1
    assert cuerpo["asp"]["asp_registrados"] >= 1
    assert cuerpo["asp"]["postas_activas"] >= 1
    assert cuerpo["cuadros"]["cuadros_activos"] >= 1


def test_resumen_incluye_guardia_asp_de_hoy(
    cliente_admin, cabeceras, bd, escenario_basico
):
    posta = escenario_basico["posta"]
    turno = escenario_basico["turno"]
    asp = escenario_basico["asp"]
    hoy = date.today()

    alta = cliente_admin.post(
        "/api/v1/guardias",
        json={
            "asp_id": asp["id"],
            "posta_id": posta["id"],
            "turno_posta_id": turno["id"],
            "fecha": hoy.isoformat(),
        },
        headers=cabeceras,
    )
    assert alta.status_code == 201, alta.text

    cuerpo = cliente_admin.get(
        "/api/v1/dashboard/resumen", headers=cabeceras
    ).json()
    guardias = cuerpo["asp"]["guardias_hoy"]
    assert len(guardias) == 1
    assert guardias[0]["asp_id"] == asp["id"]
    assert guardias[0]["posta_nombre"] == posta["nombre"]
    assert cuerpo["asp"]["hoy_total"] == 1
    assert cuerpo["asp"]["hoy_por_estado"]["planificada"] == 1


def test_resumen_incluye_guardia_de_cuadro_de_hoy(
    cliente_admin, cabeceras, bd, crear_escenario
):
    escenario = crear_escenario()
    aprobacion = cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{escenario['plan']['id']}/enviar",
        headers=cabeceras,
    )
    assert aprobacion.status_code == 200, aprobacion.text
    cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{escenario['plan']['id']}/aprobar",
        json={},
        headers=cabeceras,
    )

    cuerpo = cliente_admin.get(
        "/api/v1/dashboard/resumen", headers=cabeceras
    ).json()
    guardias = cuerpo["cuadros"]["guardias_hoy"]
    assert any(g["id"] == escenario["guardia"]["id"] for g in guardias)


def test_resumen_corrige_tendencia(cliente_admin, cabeceras, escenario_basico):
    cuerpo = cliente_admin.get(
        "/api/v1/dashboard/resumen", headers=cabeceras
    ).json()
    assert cuerpo["tendencia"]
    for dia in cuerpo["tendencia"]:
        assert set(dia) >= {
            "fecha",
            "asp_finalizadas",
            "asp_ausentes",
            "asp_pendientes",
            "cuadros_finalizadas",
            "cuadros_incumplidas",
            "cuadros_pendientes",
            "incidencias",
        }
