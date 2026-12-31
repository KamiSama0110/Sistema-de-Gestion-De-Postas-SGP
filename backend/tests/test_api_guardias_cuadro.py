"""Pruebas de las guardias de cuadro: ciclo de vida, panel del cuadro e incidencias."""

from datetime import date, datetime, timedelta

import pytest

from fabricas import crear_cuadro

from app.core.security import create_access_token
from app.models.usuario import Usuario


def _aprobar(cliente, plan):
    assert (
        cliente.post(f"/api/v1/planes-guardia-cuadro/{plan['id']}/enviar").status_code
        == 200
    )
    assert (
        cliente.post(f"/api/v1/planes-guardia-cuadro/{plan['id']}/aprobar").status_code
        == 200
    )


@pytest.fixture
def escenario(crear_escenario):
    return crear_escenario()


def test_iniciar_guardia_de_plan_borrador_no_permitido(cliente_admin, escenario):
    respuesta = cliente_admin.post(
        f"/api/v1/guardias-cuadro/{escenario['guardia']['id']}/iniciar"
    )
    assert respuesta.status_code == 400
    assert "planes aprobados" in respuesta.json()["detail"]


def test_flujo_iniciar_y_finalizar(cliente_admin, escenario):
    _aprobar(cliente_admin, escenario["plan"])
    guardia_id = escenario["guardia"]["id"]

    inicio = cliente_admin.post(f"/api/v1/guardias-cuadro/{guardia_id}/iniciar")
    assert inicio.status_code == 200
    assert inicio.json()["estado"] == "activa"
    assert inicio.json()["inicio_real"] is not None

    fin = cliente_admin.post(
        f"/api/v1/guardias-cuadro/{guardia_id}/finalizar",
        json={"fin_real": (datetime.now() + timedelta(hours=8)).isoformat()},
    )
    assert fin.status_code == 200
    assert fin.json()["estado"] == "finalizada"


def test_finalizar_antes_de_iniciar_falla(cliente_admin, escenario):
    _aprobar(cliente_admin, escenario["plan"])
    guardia_id = escenario["guardia"]["id"]
    cliente_admin.post(f"/api/v1/guardias-cuadro/{guardia_id}/iniciar")

    respuesta = cliente_admin.post(
        f"/api/v1/guardias-cuadro/{guardia_id}/finalizar",
        json={"fin_real": (datetime.now() - timedelta(hours=1)).isoformat()},
    )
    assert respuesta.status_code == 400
    assert "posterior a la de inicio" in respuesta.json()["detail"]


def test_incumplir_guardia(cliente_admin, escenario):
    _aprobar(cliente_admin, escenario["plan"])
    guardia_id = escenario["guardia"]["id"]

    respuesta = cliente_admin.post(
        f"/api/v1/guardias-cuadro/{guardia_id}/incumplir",
        json={"motivo": "No se presentó", "justificada": True},
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "incumplida"
    assert cuerpo["motivo_incumplimiento"] == "No se presentó"
    assert cuerpo["justificada"] is True

    repetida = cliente_admin.post(
        f"/api/v1/guardias-cuadro/{guardia_id}/incumplir",
        json={"motivo": "Otra vez", "justificada": False},
    )
    assert repetida.status_code == 400


def test_cancelar_guardia_de_cuadro(cliente_admin, escenario):
    respuesta = cliente_admin.post(
        f"/api/v1/guardias-cuadro/{escenario['guardia']['id']}/cancelar",
        json={"motivo": "Cambio de turno"},
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "cancelada"
    assert cuerpo["motivo_cancelacion"] == "Cambio de turno"


def test_motivo_de_cancelacion_obligatorio(cliente_admin, escenario):
    respuesta = cliente_admin.post(
        f"/api/v1/guardias-cuadro/{escenario['guardia']['id']}/cancelar", json={}
    )
    assert respuesta.status_code == 422


def test_listar_guardias_de_cuadro_con_filtros(cliente_admin, escenario):
    listado = cliente_admin.get(
        "/api/v1/guardias-cuadro", params={"plan_id": escenario["plan"]["id"]}
    ).json()
    assert listado["total"] == 1
    assert listado["items"][0]["cuadro_nombre"] == "Luis Gómez"

    por_estado = cliente_admin.get(
        "/api/v1/guardias-cuadro", params={"estado": "finalizada"}
    ).json()
    assert por_estado["total"] == 0

    por_busqueda = cliente_admin.get(
        "/api/v1/guardias-cuadro", params={"buscar": "luis"}
    ).json()
    assert por_busqueda["total"] == 1


def test_eliminar_guardia_planificada(cliente_admin, escenario):
    respuesta = cliente_admin.delete(
        f"/api/v1/guardias-cuadro/{escenario['guardia']['id']}"
    )
    assert respuesta.status_code == 204
    assert (
        cliente_admin.get(
            "/api/v1/guardias-cuadro",
            params={"plan_id": escenario["plan"]["id"]},
        ).json()["total"]
        == 0
    )


def test_mis_guardias_solo_muestra_planes_aprobados(cliente_admin, escenario):
    cabeceras = escenario["cabeceras"]

    antes = cliente_admin.get("/api/v1/mis-guardias", headers=cabeceras).json()
    assert antes["total"] == 0

    _aprobar(cliente_admin, escenario["plan"])

    despues = cliente_admin.get("/api/v1/mis-guardias", headers=cabeceras).json()
    assert despues["total"] == 1
    assert despues["items"][0]["franja_nombre"] == "Diurna"

    anio = date.today().year
    por_mes = cliente_admin.get(
        "/api/v1/mis-guardias",
        params={"anio": anio, "mes": date.today().month},
        headers=cabeceras,
    ).json()
    assert por_mes["total"] == 1

    otro_mes = cliente_admin.get(
        "/api/v1/mis-guardias",
        params={"anio": anio, "mes": 1 if date.today().month != 1 else 2},
        headers=cabeceras,
    ).json()
    assert otro_mes["total"] == 0


def test_mi_guardia_de_otro_cuadro_es_404(cliente_admin, escenario, bd, hash_admin):
    _aprobar(cliente_admin, escenario["plan"])
    guardia_id = escenario["guardia"]["id"]

    propio = cliente_admin.get(
        f"/api/v1/mis-guardias/{guardia_id}", headers=escenario["cabeceras"]
    )
    assert propio.status_code == 200

    ajeno = crear_cuadro(
        cliente_admin,
        cargo_id=escenario["cargo"]["id"],
        nombre="Pedro",
        apellidos="Sosa",
        ci="85020232345",
        sexo="femenino",
    )
    bd.agregar(
        Usuario(
            username="cuadro.ajeno",
            hashed_password=hash_admin,
            rol="cuadro",
            cuadro_id=ajeno["id"],
            activo=True,
        )
    )
    token_ajeno = create_access_token({"sub": "cuadro.ajeno"})
    respuesta = cliente_admin.get(
        f"/api/v1/mis-guardias/{guardia_id}",
        headers={"Authorization": f"Bearer {token_ajeno}"},
    )
    assert respuesta.status_code == 404


def test_mi_planificacion(cliente_admin, escenario):
    _aprobar(cliente_admin, escenario["plan"])
    respuesta = cliente_admin.get(
        "/api/v1/mi-planificacion",
        params={"anio": date.today().year, "mes": date.today().month},
        headers=escenario["cabeceras"],
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["plan_id"] == escenario["plan"]["id"]
    assert len(cuerpo["guardias"]) == 1
    assert cuerpo["guardias"][0]["cuadro_id"] == escenario["cuadro"]["id"]


def test_opciones_de_incidencia(cliente_admin, escenario):
    respuesta = cliente_admin.get(
        "/api/v1/mis-guardias/opciones-incidencia", headers=escenario["cabeceras"]
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["postas"] == []
    assert cuerpo["asp"] == []


def test_registrar_y_consultar_incidencia(cliente_admin, escenario):
    _aprobar(cliente_admin, escenario["plan"])
    guardia_id = escenario["guardia"]["id"]
    cliente_admin.post(f"/api/v1/guardias-cuadro/{guardia_id}/iniciar")

    creacion = cliente_admin.post(
        f"/api/v1/mis-guardias/{guardia_id}/incidencias",
        json={
            "tipo": "incidente",
            "severidad": "media",
            "descripcion": "Puerta forzada",
            "acciones_tomadas": "Se avisó al jefe de turno",
        },
        headers=escenario["cabeceras"],
    )
    assert creacion.status_code == 201, creacion.text
    incidencia = creacion.json()
    assert incidencia["cuadro_id"] == escenario["cuadro"]["id"]
    assert incidencia["estado"] if "estado" in incidencia else True

    listado = cliente_admin.get(
        f"/api/v1/mis-guardias/{guardia_id}/incidencias",
        headers=escenario["cabeceras"],
    ).json()
    assert listado["total"] == 1

    actualizacion = cliente_admin.patch(
        f"/api/v1/mis-incidencias/{incidencia['id']}",
        json={"requiere_seguimiento": True},
        headers=escenario["cabeceras"],
    )
    assert actualizacion.status_code == 200
    assert actualizacion.json()["requiere_seguimiento"] is True


def test_incidencia_fuera_de_las_24_horas_es_rechazada(
    cliente_admin, crear_escenario
):
    fecha = date.today() + timedelta(days=3)
    escenario = crear_escenario(fecha)
    _aprobar(cliente_admin, escenario["plan"])

    respuesta = cliente_admin.post(
        f"/api/v1/mis-guardias/{escenario['guardia']['id']}/incidencias",
        json={"tipo": "incidente", "descripcion": "Prueba"},
        headers=escenario["cabeceras"],
    )
    assert respuesta.status_code == 400
    assert "24 horas" in respuesta.json()["detail"]


def test_incidencia_en_guardia_planificada_cercana(cliente_admin, escenario):
    # La regla permite registrar incidencias en las 24 h previas/posteriores
    # aunque la guardia siga planificada (por ejemplo, al llegar al puesto).
    _aprobar(cliente_admin, escenario["plan"])
    respuesta = cliente_admin.post(
        f"/api/v1/mis-guardias/{escenario['guardia']['id']}/incidencias",
        json={"tipo": "incidente", "descripcion": "Prueba"},
        headers=escenario["cabeceras"],
    )
    assert respuesta.status_code == 201


def test_admin_lista_y_edita_incidencias(cliente_admin, escenario):
    _aprobar(cliente_admin, escenario["plan"])
    guardia_id = escenario["guardia"]["id"]
    cliente_admin.post(f"/api/v1/guardias-cuadro/{guardia_id}/iniciar")
    incidencia = cliente_admin.post(
        f"/api/v1/mis-guardias/{guardia_id}/incidencias",
        json={"tipo": "incidente", "descripcion": "Ruido en el perímetro"},
        headers=escenario["cabeceras"],
    ).json()

    listado = cliente_admin.get("/api/v1/incidencias-cuadro").json()
    assert listado["total"] == 1
    assert listado["items"][0]["cuadro_nombre"] == "Luis Gómez"

    detalle = cliente_admin.get(f"/api/v1/incidencias-cuadro/{incidencia['id']}")
    assert detalle.status_code == 200

    actualizada = cliente_admin.patch(
        f"/api/v1/incidencias-cuadro/{incidencia['id']}",
        json={"severidad": "alta", "acciones_tomadas": "Ronda extra"},
    )
    assert actualizada.status_code == 200
    assert actualizada.json()["severidad"] == "alta"


def test_incidencia_inexistente(cliente_admin):
    assert cliente_admin.get("/api/v1/incidencias-cuadro/999").status_code == 404
