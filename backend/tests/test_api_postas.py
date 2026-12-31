"""Pruebas de postas y sus turnos."""

from fabricas import crear_posta, turno


def test_crear_posta_con_turnos(cliente_admin):
    posta = crear_posta(
        cliente_admin,
        nombre="Central",
        turnos=[
            turno("Diurno", "08:00:00", "20:00:00", 2),
            turno("Nocturno", "20:00:00", "08:00:00", 1),
        ],
    )
    assert posta["activa"] is True
    assert len(posta["turnos"]) == 2

    diurno, nocturno = posta["turnos"]
    assert diurno["cruza_medianoche"] is False
    assert diurno["asp_requeridos"] == 2
    assert nocturno["cruza_medianoche"] is True


def test_crear_posta_sin_turnos(cliente_admin):
    posta = crear_posta(cliente_admin, nombre="Vacía", turnos=[])
    assert posta["turnos"] == []


def test_nombre_de_posta_duplicado(cliente_admin):
    crear_posta(cliente_admin, nombre="Central")
    respuesta = cliente_admin.post(
        "/api/v1/postas", json={"nombre": "Central", "tipo": "interior", "turnos": []}
    )
    assert respuesta.status_code == 409
    assert "Ya existe una posta" in respuesta.json()["detail"]


def test_nombre_de_posta_vacio(cliente_admin):
    respuesta = cliente_admin.post(
        "/api/v1/postas", json={"nombre": "   ", "tipo": "interior", "turnos": []}
    )
    assert respuesta.status_code == 422


def test_turno_con_horas_iguales_es_rechazado(cliente_admin):
    respuesta = cliente_admin.post(
        "/api/v1/postas",
        json={
            "nombre": "Central",
            "tipo": "interior",
            "turnos": [turno("Malo", "08:00:00", "08:00:00")],
        },
    )
    assert respuesta.status_code == 422


def test_turno_con_asp_requeridos_fuera_de_rango(cliente_admin):
    for requeridos in (0, 101):
        respuesta = cliente_admin.post(
            "/api/v1/postas",
            json={
                "nombre": f"Posta {requeridos}",
                "tipo": "interior",
                "turnos": [turno("Diurno", "08:00:00", "20:00:00", requeridos)],
            },
        )
        assert respuesta.status_code == 422


def test_listado_de_postas_con_total_de_turnos(cliente_admin):
    crear_posta(cliente_admin, nombre="Central", turnos=[turno("A"), turno("B", "20:00:00", "23:00:00")])
    crear_posta(cliente_admin, nombre="Perimetral", tipo="perimetral", turnos=[turno("C")])

    listado = cliente_admin.get("/api/v1/postas").json()
    assert listado["total"] == 2
    turnos_por_posta = {p["nombre"]: p["total_turnos"] for p in listado["items"]}
    assert turnos_por_posta == {"Central": 2, "Perimetral": 1}


def test_filtros_de_postas(cliente_admin):
    crear_posta(cliente_admin, nombre="Central", tipo="interior")
    crear_posta(cliente_admin, nombre="Móvil", tipo="movil")

    por_tipo = cliente_admin.get("/api/v1/postas", params={"tipo": "movil"}).json()
    assert [p["nombre"] for p in por_tipo["items"]] == ["Móvil"]

    por_nombre = cliente_admin.get("/api/v1/postas", params={"buscar": "centr"}).json()
    assert [p["nombre"] for p in por_nombre["items"]] == ["Central"]


def test_cambiar_estado_de_posta(cliente_admin):
    posta = crear_posta(cliente_admin, nombre="Central")

    respuesta = cliente_admin.patch(
        f"/api/v1/postas/{posta['id']}/estado", params={"activa": False}
    )
    assert respuesta.status_code == 200
    assert respuesta.json()["activa"] is False

    inactivas = cliente_admin.get("/api/v1/postas", params={"activa": False}).json()
    assert inactivas["total"] == 1
    activas = cliente_admin.get("/api/v1/postas", params={"activa": True}).json()
    assert activas["total"] == 0


def test_agregar_turno_a_una_posta(cliente_admin):
    posta = crear_posta(cliente_admin, nombre="Central", turnos=[])
    respuesta = cliente_admin.post(
        f"/api/v1/postas/{posta['id']}/turnos",
        json=turno("Nocturno", "20:00:00", "08:00:00"),
    )
    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["cruza_medianoche"] is True
    assert cuerpo["posta_id"] == posta["id"]


def test_turno_duplicado_en_la_misma_posta(cliente_admin):
    posta = crear_posta(cliente_admin, nombre="Central", turnos=[turno("Diurno")])
    respuesta = cliente_admin.post(
        f"/api/v1/postas/{posta['id']}/turnos",
        json=turno("Diurno", "08:00:00", "20:00:00"),
    )
    assert respuesta.status_code == 409
    assert "Ya existe un turno" in respuesta.json()["detail"]


def test_no_se_agregan_turnos_a_una_posta_inactiva(cliente_admin):
    posta = crear_posta(cliente_admin, nombre="Central", turnos=[])
    cliente_admin.patch(f"/api/v1/postas/{posta['id']}/estado", params={"activa": False})

    respuesta = cliente_admin.post(
        f"/api/v1/postas/{posta['id']}/turnos", json=turno("Diurno")
    )
    assert respuesta.status_code == 409
    assert respuesta.json()["detail"] == "La posta está inactiva"


def test_actualizar_turno_recalcula_cruza_medianoche(cliente_admin):
    posta = crear_posta(cliente_admin, nombre="Central", turnos=[turno("Diurno")])
    turno_id = posta["turnos"][0]["id"]

    respuesta = cliente_admin.patch(
        f"/api/v1/postas/turnos/{turno_id}",
        json={"hora_inicio": "20:00:00", "hora_fin": "06:00:00"},
    )
    assert respuesta.status_code == 200
    assert respuesta.json()["cruza_medianoche"] is True


def test_actualizar_turno_con_horas_iguales(cliente_admin):
    posta = crear_posta(cliente_admin, nombre="Central", turnos=[turno("Diurno")])
    turno_id = posta["turnos"][0]["id"]

    respuesta = cliente_admin.patch(
        f"/api/v1/postas/turnos/{turno_id}",
        json={"hora_inicio": "09:00:00", "hora_fin": "09:00:00"},
    )
    assert respuesta.status_code == 422


def test_listar_turnos_con_filtro_por_posta(cliente_admin):
    primera = crear_posta(cliente_admin, nombre="Central", turnos=[turno("A")])
    crear_posta(cliente_admin, nombre="Móvil", tipo="movil", turnos=[turno("B")])

    listado = cliente_admin.get(
        "/api/v1/postas/turnos", params={"posta_id": primera["id"]}
    ).json()
    assert listado["total"] == 1
    assert listado["items"][0]["posta_nombre"] == "Central"
    assert listado["items"][0]["nombre"] == "A"


def test_buscar_turnos_por_nombre_de_posta_o_de_turno(cliente_admin):
    crear_posta(cliente_admin, nombre="Central", turnos=[turno("Diurno")])

    por_turno = cliente_admin.get("/api/v1/postas/turnos", params={"buscar": "diur"}).json()
    assert por_turno["total"] == 1

    por_posta = cliente_admin.get("/api/v1/postas/turnos", params={"buscar": "central"}).json()
    assert por_posta["total"] == 1


def test_obtener_posta_inexistente(cliente_admin):
    assert cliente_admin.get("/api/v1/postas/999").status_code == 404


def test_renombrar_posta_a_un_nombre_existente(cliente_admin):
    crear_posta(cliente_admin, nombre="Central")
    otra = crear_posta(cliente_admin, nombre="Móvil", tipo="movil")

    respuesta = cliente_admin.patch(
        f"/api/v1/postas/{otra['id']}", json={"nombre": "Central"}
    )
    assert respuesta.status_code == 409
