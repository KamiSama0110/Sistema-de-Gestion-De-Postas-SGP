"""Pruebas del padrón de ASP (Alta, listado, actualización y estados)."""

from datetime import date, timedelta

from fabricas import (
    CI_FEMENINO,
    CI_MASCULINO,
    crear_asp,
    crear_cargo,
    crear_posta,
    fecha_futura,
    turno,
)


def _cuerpo_asp(**cambios):
    cuerpo = {
        "ci": CI_FEMENINO,
        "nombre": "Ana",
        "apellidos": "Pérez",
        "fecha_nacimiento": "1990-01-01",
        "sexo": "femenino",
        "nivel_escolaridad": "universitario",
        "telefono": "55512345",
        "fecha_ingreso": "2015-03-01",
        "cargo_id": 1,
    }
    cuerpo.update(cambios)
    return cuerpo


def test_crear_asp_normaliza_telefono_y_textos(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    respuesta = cliente_admin.post(
        "/api/v1/asp",
        json=_cuerpo_asp(nombre="  Ana ", cargo_id=cargo["id"]),
    )
    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["nombre"] == "Ana"
    assert cuerpo["telefono"] == "+5355512345"
    assert cuerpo["estado"] == "activo"
    assert cuerpo["fecha_ingreso"] == "2015-03-01"


def test_ci_duplicado(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    crear_asp(cliente_admin, cargo_id=cargo["id"])

    respuesta = cliente_admin.post(
        "/api/v1/asp", json=_cuerpo_asp(cargo_id=cargo["id"])
    )
    assert respuesta.status_code == 409
    assert "Ya existe un ASP con el CI" in respuesta.json()["detail"]


def test_ci_debe_coincidir_con_la_fecha_de_nacimiento(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    respuesta = cliente_admin.post(
        "/api/v1/asp",
        json=_cuerpo_asp(fecha_nacimiento="1991-01-01", cargo_id=cargo["id"]),
    )
    assert respuesta.status_code == 422
    assert "coincidir con la fecha de nacimiento" in respuesta.text


def test_ci_debe_tener_paridad_con_el_sexo(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    respuesta = cliente_admin.post(
        "/api/v1/asp",
        json=_cuerpo_asp(sexo="masculino", cargo_id=cargo["id"]),
    )
    assert respuesta.status_code == 422
    assert "séptimo dígito" in respuesta.text


def test_ci_con_formato_invalido(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    respuesta = cliente_admin.post(
        "/api/v1/asp", json=_cuerpo_asp(ci="123", cargo_id=cargo["id"])
    )
    assert respuesta.status_code == 422


def test_fecha_de_nacimiento_debe_estar_entre_18_y_100_anios(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    recien_nacido = date.today() - timedelta(days=365 * 10)
    respuesta = cliente_admin.post(
        "/api/v1/asp",
        json=_cuerpo_asp(
            ci=recien_nacido.strftime("%y%m%d") + "32345",
            fecha_nacimiento=recien_nacido.isoformat(),
            cargo_id=cargo["id"],
        ),
    )
    assert respuesta.status_code == 422
    assert "entre 18 y 100 años" in respuesta.text


def test_fecha_de_ingreso_no_puede_ser_futura(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    futuro = (date.today() + timedelta(days=1)).isoformat()
    respuesta = cliente_admin.post(
        "/api/v1/asp", json=_cuerpo_asp(fecha_ingreso=futuro, cargo_id=cargo["id"])
    )
    assert respuesta.status_code == 422
    assert "no puede ser posterior a hoy" in respuesta.text


def test_fecha_de_ingreso_debe_ser_18_anios_despues_del_nacimiento(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    respuesta = cliente_admin.post(
        "/api/v1/asp",
        json=_cuerpo_asp(fecha_ingreso="2005-03-01", cargo_id=cargo["id"]),
    )
    assert respuesta.status_code == 422
    assert "al menos 18 años" in respuesta.text


def test_cargo_de_ambito_cuadro_no_sirve_para_un_asp(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Solo cuadro", ambito="cuadro")
    respuesta = cliente_admin.post(
        "/api/v1/asp", json=_cuerpo_asp(cargo_id=cargo["id"])
    )
    assert respuesta.status_code == 400
    assert "no existe o está inactivo" in respuesta.json()["detail"]


def test_telefono_invalido(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    respuesta = cliente_admin.post(
        "/api/v1/asp", json=_cuerpo_asp(telefono="123", cargo_id=cargo["id"])
    )
    assert respuesta.status_code == 422


def test_listar_asp_con_filtros(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    crear_asp(cliente_admin, cargo_id=cargo["id"], nombre="Ana", apellidos="Pérez")
    crear_asp(
        cliente_admin,
        cargo_id=cargo["id"],
        ci=CI_MASCULINO,
        nombre="Luis",
        apellidos="Gómez",
        fecha_nacimiento="1988-03-15",
        sexo="masculino",
        fecha_ingreso="2010-01-10",
    )

    todos = cliente_admin.get("/api/v1/asp").json()
    assert todos["total"] == 2

    por_nombre = cliente_admin.get("/api/v1/asp", params={"buscar": "luis"}).json()
    assert [a["nombre"] for a in por_nombre["items"]] == ["Luis"]

    por_ci = cliente_admin.get(
        "/api/v1/asp", params={"buscar": CI_MASCULINO}
    ).json()
    assert por_ci["total"] == 1

    cliente_admin.patch(
        f"/api/v1/asp/{todos['items'][0]['id']}/estado",
        json={"estado": "suspendido"},
    )
    suspendidos = cliente_admin.get(
        "/api/v1/asp", params={"estado": "suspendido"}
    ).json()
    assert suspendidos["total"] == 1


def test_obtener_asp_inexistente(cliente_admin):
    assert cliente_admin.get("/api/v1/asp/999").status_code == 404


def test_actualizar_asp(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    asp = crear_asp(cliente_admin, cargo_id=cargo["id"])

    respuesta = cliente_admin.patch(
        f"/api/v1/asp/{asp['id']}",
        json={"apellidos": "Pérez Ruiz", "direccion": "Calle 5 #10"},
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["apellidos"] == "Pérez Ruiz"
    assert cuerpo["direccion"] == "Calle 5 #10"


def test_actualizar_ci_a_uno_ya_registrado(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    primero = crear_asp(cliente_admin, cargo_id=cargo["id"])
    segundo = crear_asp(
        cliente_admin,
        cargo_id=cargo["id"],
        ci=CI_MASCULINO,
        nombre="Luis",
        apellidos="Gómez",
        fecha_nacimiento="1988-03-15",
        sexo="masculino",
        fecha_ingreso="2010-01-10",
    )

    respuesta = cliente_admin.patch(
        f"/api/v1/asp/{segundo['id']}",
        json={"ci": primero["ci"], "fecha_nacimiento": "1990-01-01", "sexo": "femenino"},
    )
    assert respuesta.status_code == 409


def test_actualizar_fecha_de_ingreso_incoherente(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    asp = crear_asp(cliente_admin, cargo_id=cargo["id"])
    respuesta = cliente_admin.patch(
        f"/api/v1/asp/{asp['id']}", json={"fecha_ingreso": "2005-01-01"}
    )
    assert respuesta.status_code == 400
    assert "18 anos" in respuesta.json()["detail"]


def test_transiciones_de_estado_validas(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    asp = crear_asp(cliente_admin, cargo_id=cargo["id"])

    suspendido = cliente_admin.patch(
        f"/api/v1/asp/{asp['id']}/estado", json={"estado": "suspendido"}
    )
    assert suspendido.status_code == 200
    assert suspendido.json()["estado"] == "suspendido"

    reactivado = cliente_admin.patch(
        f"/api/v1/asp/{asp['id']}/estado", json={"estado": "activo"}
    )
    assert reactivado.status_code == 200
    assert reactivado.json()["estado"] == "activo"


def test_transicion_de_estado_invalida(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    asp = crear_asp(cliente_admin, cargo_id=cargo["id"])

    respuesta = cliente_admin.patch(
        f"/api/v1/asp/{asp['id']}/estado", json={"estado": "activo"}
    )
    assert respuesta.status_code == 400
    assert "No se puede transicionar" in respuesta.json()["detail"]


def test_baja_definitiva_es_terminal(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    asp = crear_asp(cliente_admin, cargo_id=cargo["id"])

    cliente_admin.patch(
        f"/api/v1/asp/{asp['id']}/estado", json={"estado": "baja_definitiva"}
    )
    respuesta = cliente_admin.patch(
        f"/api/v1/asp/{asp['id']}/estado", json={"estado": "activo"}
    )
    assert respuesta.status_code == 400


def test_cambiar_estado_informa_las_guardias_afectadas(cliente_admin):
    cargo = crear_cargo(cliente_admin)
    asp = crear_asp(cliente_admin, cargo_id=cargo["id"])
    posta = crear_posta(cliente_admin, nombre="Central", turnos=[turno()])
    turno_id = posta["turnos"][0]["id"]

    guardia = cliente_admin.post(
        "/api/v1/guardias",
        json={"asp_id": asp["id"], "turno_posta_id": turno_id, "fecha": fecha_futura(3)},
    )
    assert guardia.status_code == 201, guardia.text

    respuesta = cliente_admin.patch(
        f"/api/v1/asp/{asp['id']}/estado",
        json={"estado": "baja_temporal", "observacion": "Traslado"},
    )
    assert respuesta.status_code == 200
    afectadas = respuesta.json()["guardias_afectadas"]
    assert len(afectadas) == 1
    assert afectadas[0]["posta_nombre"] == "Central"
    assert afectadas[0]["turno_nombre"] == "Diurno"
    assert respuesta.json()["observaciones"] == "Traslado"
