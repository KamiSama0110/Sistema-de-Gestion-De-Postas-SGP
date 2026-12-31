"""Pruebas del catálogo de cargos."""

import pytest

from fabricas import CI_FEMENINO_2, crear_asp, crear_cargo, crear_cuadro


def test_crear_cargo(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Enfermero", ambito="asp")
    assert cargo["id"] > 0
    assert cargo["nombre"] == "Enfermero"
    assert cargo["ambito"] == "asp"
    assert cargo["activo"] is True


def test_crear_cargo_normaliza_el_nombre(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="  Enfermero  ")
    assert cargo["nombre"] == "Enfermero"


def test_nombre_duplicado_sin_importar_mayusculas_ni_espacios(cliente_admin):
    crear_cargo(cliente_admin, nombre="Enfermero")
    respuesta = cliente_admin.post(
        "/api/v1/cargos", json={"nombre": "  ENFERMERO ", "ambito": "ambos"}
    )
    assert respuesta.status_code == 409
    assert "Ya existe un cargo" in respuesta.json()["detail"]


def test_nombre_vacio_es_rechazado(cliente_admin):
    respuesta = cliente_admin.post("/api/v1/cargos", json={"nombre": "   "})
    assert respuesta.status_code == 422


def test_ambito_invalido_es_rechazado(cliente_admin):
    respuesta = cliente_admin.post(
        "/api/v1/cargos", json={"nombre": "Chofer", "ambito": "marciano"}
    )
    assert respuesta.status_code == 422


def test_listado_solo_activos_por_defecto(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Enfermero")
    crear_cargo(cliente_admin, nombre="Chofer")
    cliente_admin.patch(f"/api/v1/cargos/{cargo['id']}/estado", json={"activo": False})

    activos = cliente_admin.get("/api/v1/cargos").json()
    assert activos["total"] == 1
    assert activos["items"][0]["nombre"] == "Chofer"

    todos = cliente_admin.get("/api/v1/cargos", params={"solo_activos": False}).json()
    assert todos["total"] == 2


def test_filtro_por_ambito_incluye_los_compartidos(cliente_admin):
    crear_cargo(cliente_admin, nombre="Solo ASP", ambito="asp")
    crear_cargo(cliente_admin, nombre="Solo cuadro", ambito="cuadro")
    crear_cargo(cliente_admin, nombre="Compartido", ambito="ambos")

    asp = cliente_admin.get("/api/v1/cargos", params={"ambito": "asp"}).json()
    assert {c["nombre"] for c in asp["items"]} == {"Solo ASP", "Compartido"}

    cuadro = cliente_admin.get("/api/v1/cargos", params={"ambito": "cuadro"}).json()
    assert {c["nombre"] for c in cuadro["items"]} == {"Solo cuadro", "Compartido"}


def test_busqueda_por_nombre_y_descripcion(cliente_admin):
    crear_cargo(cliente_admin, nombre="Enfermero", descripcion="Turno rotativo")
    crear_cargo(cliente_admin, nombre="Chofer", descripcion="Transporte")

    por_nombre = cliente_admin.get("/api/v1/cargos", params={"buscar": "enfer"}).json()
    assert [c["nombre"] for c in por_nombre["items"]] == ["Enfermero"]

    por_descripcion = cliente_admin.get(
        "/api/v1/cargos", params={"buscar": "transporte"}
    ).json()
    assert [c["nombre"] for c in por_descripcion["items"]] == ["Chofer"]


def test_busqueda_no_interpreta_comodines(cliente_admin):
    crear_cargo(cliente_admin, nombre="Enfermero")
    respuesta = cliente_admin.get("/api/v1/cargos", params={"buscar": "%"})
    assert respuesta.status_code == 200
    assert respuesta.json()["total"] == 0


def test_paginacion(cliente_admin):
    crear_cargo(cliente_admin, nombre="A")
    crear_cargo(cliente_admin, nombre="B")

    primera = cliente_admin.get(
        "/api/v1/cargos", params={"page": 1, "size": 1}
    ).json()
    assert primera["total"] == 2
    assert len(primera["items"]) == 1
    assert primera["items"][0]["nombre"] == "A"

    segunda = cliente_admin.get(
        "/api/v1/cargos", params={"page": 2, "size": 1}
    ).json()
    assert segunda["items"][0]["nombre"] == "B"


@pytest.mark.parametrize("params", [{"page": 0}, {"size": 0}, {"size": 101}])
def test_paginacion_invalida(cliente_admin, params):
    assert cliente_admin.get("/api/v1/cargos", params=params).status_code == 422


def test_obtener_cargo_inexistente(cliente_admin):
    respuesta = cliente_admin.get("/api/v1/cargos/999")
    assert respuesta.status_code == 404


def test_actualizar_cargo_sincroniza_el_texto_de_los_cuadros(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Enfermero")
    cuadro = crear_cuadro(cliente_admin, cargo_id=cargo["id"])

    respuesta = cliente_admin.patch(
        f"/api/v1/cargos/{cargo['id']}", json={"nombre": "Enfermero jefe"}
    )
    assert respuesta.status_code == 200
    assert respuesta.json()["nombre"] == "Enfermero jefe"

    detalle = cliente_admin.get(f"/api/v1/cuadros/{cuadro['id']}").json()
    assert detalle["cargo"] == "Enfermero jefe"


def test_renombrar_a_un_nombre_existente_falla(cliente_admin):
    primero = crear_cargo(cliente_admin, nombre="Enfermero")
    crear_cargo(cliente_admin, nombre="Chofer")
    respuesta = cliente_admin.patch(
        f"/api/v1/cargos/{primero['id']}", json={"nombre": "chofer"}
    )
    assert respuesta.status_code == 409


def test_desactivar_cargo_informa_los_afectados(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Enfermero")
    crear_asp(cliente_admin, cargo_id=cargo["id"])
    crear_cuadro(cliente_admin, cargo_id=cargo["id"])

    respuesta = cliente_admin.patch(
        f"/api/v1/cargos/{cargo['id']}/estado", json={"activo": False}
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["activo"] is False
    assert cuerpo["asp_activos_afectados"] == 1
    assert cuerpo["cuadro_activos_afectados"] == 1


def test_no_se_puede_asignar_un_cargo_inactivo(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Enfermero")
    cliente_admin.patch(f"/api/v1/cargos/{cargo['id']}/estado", json={"activo": False})

    respuesta = cliente_admin.post(
        "/api/v1/asp",
        json={
            "ci": CI_FEMENINO_2,
            "nombre": "Beatriz",
            "apellidos": "Ruiz",
            "fecha_nacimiento": "1985-02-02",
            "sexo": "femenino",
            "nivel_escolaridad": "universitario",
            "fecha_ingreso": "2012-05-01",
            "cargo_id": cargo["id"],
        },
    )
    assert respuesta.status_code == 400
    assert "no existe o está inactivo" in respuesta.json()["detail"]
