"""Pruebas de feriados y franjas horarias."""

from fabricas import crear_franja


def test_crear_feriado(cliente_admin):
    respuesta = cliente_admin.post(
        "/api/v1/feriados", json={"fecha": "2026-01-01", "descripcion": "Año Nuevo"}
    )
    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["fecha"] == "2026-01-01"
    assert cuerpo["guardias_desasignadas"] == []


def test_feriado_duplicado(cliente_admin):
    cliente_admin.post(
        "/api/v1/feriados", json={"fecha": "2026-01-01", "descripcion": "Año Nuevo"}
    )
    respuesta = cliente_admin.post(
        "/api/v1/feriados", json={"fecha": "2026-01-01", "descripcion": "Repetido"}
    )
    assert respuesta.status_code == 409
    assert respuesta.json()["detail"] == "Ya existe un feriado en esa fecha"


def test_feriado_con_descripcion_vacia(cliente_admin):
    respuesta = cliente_admin.post(
        "/api/v1/feriados", json={"fecha": "2026-01-01", "descripcion": "   "}
    )
    assert respuesta.status_code == 422


def test_listar_feriados_por_anio(cliente_admin):
    cliente_admin.post(
        "/api/v1/feriados", json={"fecha": "2026-01-01", "descripcion": "Año Nuevo"}
    )
    cliente_admin.post(
        "/api/v1/feriados", json={"fecha": "2027-01-01", "descripcion": "Año Nuevo"}
    )

    de_2026 = cliente_admin.get("/api/v1/feriados", params={"anio": 2026}).json()
    assert de_2026["total"] == 1
    assert de_2026["items"][0]["fecha"] == "2026-01-01"


def test_actualizar_feriado(cliente_admin):
    feriado = cliente_admin.post(
        "/api/v1/feriados", json={"fecha": "2026-01-01", "descripcion": "Año Nuevo"}
    ).json()

    respuesta = cliente_admin.patch(
        f"/api/v1/feriados/{feriado['id']}", json={"descripcion": "Inicio de año"}
    )
    assert respuesta.status_code == 200
    assert respuesta.json()["descripcion"] == "Inicio de año"


def test_actualizar_feriado_a_una_fecha_ocupada(cliente_admin):
    primero = cliente_admin.post(
        "/api/v1/feriados", json={"fecha": "2026-01-01", "descripcion": "Año Nuevo"}
    ).json()
    cliente_admin.post(
        "/api/v1/feriados", json={"fecha": "2026-12-31", "descripcion": "Fin de año"}
    )

    respuesta = cliente_admin.patch(
        f"/api/v1/feriados/{primero['id']}", json={"fecha": "2026-12-31"}
    )
    assert respuesta.status_code == 409


def test_eliminar_feriado(cliente_admin):
    feriado = cliente_admin.post(
        "/api/v1/feriados", json={"fecha": "2026-01-01", "descripcion": "Año Nuevo"}
    ).json()

    respuesta = cliente_admin.delete(f"/api/v1/feriados/{feriado['id']}")
    assert respuesta.status_code == 204
    assert cliente_admin.get("/api/v1/feriados").json()["total"] == 0


def test_eliminar_feriado_inexistente(cliente_admin):
    assert cliente_admin.delete("/api/v1/feriados/999").status_code == 404


def test_feriados_sugeridos(cliente_admin):
    respuesta = cliente_admin.get("/api/v1/feriados/sugeridos", params={"anio": 2026})
    assert respuesta.status_code == 200
    sugeridos = respuesta.json()["sugeridos"]
    assert any(s["descripcion"] == "Año Nuevo" and s["fecha"] == "2026-01-01" for s in sugeridos)


def test_cargar_feriados_sugeridos_omite_los_existentes(cliente_admin):
    cliente_admin.post(
        "/api/v1/feriados", json={"fecha": "2026-01-01", "descripcion": "Año Nuevo"}
    )

    respuesta = cliente_admin.post("/api/v1/feriados/sugeridos", params={"anio": 2026})
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["creados"] > 0
    assert cuerpo["omitidos"] == 1

    # Al repetir la carga, ya no queda nada por crear.
    repetida = cliente_admin.post(
        "/api/v1/feriados/sugeridos", params={"anio": 2026}
    ).json()
    assert repetida["creados"] == 0


def test_listar_franjas(cliente_admin, bd):
    crear_franja(bd, nombre="Diurna", hora_inicio="08:00", hora_fin="20:00")
    crear_franja(
        bd,
        nombre="Nocturna",
        hora_inicio="20:00",
        hora_fin="08:00",
        sexo_permitido="femenino",
    )

    respuesta = cliente_admin.get("/api/v1/franjas-cuadro")
    assert respuesta.status_code == 200
    franjas = respuesta.json()
    assert [f["nombre"] for f in franjas] == ["Diurna", "Nocturna"]
    assert franjas[1]["dias_semana"] == [0, 1, 2, 3, 4, 5, 6]


def test_actualizar_horario_de_una_franja(cliente_admin, bd):
    franja = crear_franja(bd, nombre="Diurna")

    respuesta = cliente_admin.patch(
        f"/api/v1/franjas-cuadro/{franja.id}",
        json={"hora_inicio": "07:00", "hora_fin": "19:00"},
    )
    assert respuesta.status_code == 200
    assert respuesta.json()["hora_inicio"] == "07:00"


def test_franja_con_horas_iguales(cliente_admin, bd):
    franja = crear_franja(bd, nombre="Diurna")

    respuesta = cliente_admin.patch(
        f"/api/v1/franjas-cuadro/{franja.id}", json={"hora_inicio": "20:00"}
    )
    assert respuesta.status_code == 400
    assert respuesta.json()["detail"] == "La hora de inicio y fin deben ser distintas"


def test_hora_con_formato_invalido(cliente_admin, bd):
    franja = crear_franja(bd, nombre="Diurna")
    respuesta = cliente_admin.patch(
        f"/api/v1/franjas-cuadro/{franja.id}", json={"hora_inicio": "25:00"}
    )
    assert respuesta.status_code == 422


def test_desactivar_franja(cliente_admin, bd):
    franja = crear_franja(bd, nombre="Diurna")
    respuesta = cliente_admin.patch(
        f"/api/v1/franjas-cuadro/{franja.id}", json={"activa": False}
    )
    assert respuesta.status_code == 200
    assert respuesta.json()["activa"] is False


def test_franja_inexistente(cliente_admin):
    respuesta = cliente_admin.patch("/api/v1/franjas-cuadro/999", json={"activa": False})
    assert respuesta.status_code == 404
