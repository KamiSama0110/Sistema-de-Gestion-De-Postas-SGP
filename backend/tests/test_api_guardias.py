"""Pruebas del ciclo de vida de las guardias de ASP."""

import warnings
from datetime import date, datetime, timedelta, timezone

from fabricas import (
    CI_MASCULINO,
    crear_asp,
    crear_cargo,
    crear_posta,
    fecha_futura,
    turno,
)


def _preparar(cliente, requeridos=1, turnos=None):
    cargo = crear_cargo(cliente)
    asp = crear_asp(cliente, cargo_id=cargo["id"], nombre="Ana", apellidos="Pérez")
    otro = crear_asp(
        cliente,
        cargo_id=cargo["id"],
        ci=CI_MASCULINO,
        nombre="Luis",
        apellidos="Gómez",
        fecha_nacimiento="1988-03-15",
        sexo="masculino",
        fecha_ingreso="2010-01-10",
    )
    posta = crear_posta(
        cliente,
        nombre="Central",
        turnos=turnos if turnos is not None else [turno(requeridos=requeridos)],
    )
    return asp, otro, posta["turnos"][0]


def _crear_guardia(cliente, asp, turno_posta, fecha=None):
    return cliente.post(
        "/api/v1/guardias",
        json={
            "asp_id": asp["id"],
            "turno_posta_id": turno_posta["id"],
            "fecha": fecha or fecha_futura(5),
        },
    )


def test_crear_guardia(cliente_admin):
    asp, _, turno_posta = _preparar(cliente_admin)
    respuesta = _crear_guardia(cliente_admin, asp, turno_posta)
    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "planificada"
    assert cuerpo["fecha"] == fecha_futura(5)


def test_asp_inexistente(cliente_admin):
    asp, _, turno_posta = _preparar(cliente_admin)
    respuesta = cliente_admin.post(
        "/api/v1/guardias",
        json={"asp_id": 999, "turno_posta_id": turno_posta["id"], "fecha": fecha_futura(5)},
    )
    assert respuesta.status_code == 404


def test_asp_inactivo_no_recibe_guardias(cliente_admin):
    asp, _, turno_posta = _preparar(cliente_admin)

    def _inactivar(sesion):
        from sqlalchemy import select

        from app.models.asp import ASP

        async def _run(s):
            resultado = await s.execute(select(ASP).where(ASP.id == asp["id"]))
            resultado.scalar_one().estado = "suspendido"

        return _run(sesion)

    # Se cambia por el flujo normal para respetar la auditoría.
    cliente_admin.patch(
        f"/api/v1/asp/{asp['id']}/estado", json={"estado": "suspendido"}
    )

    respuesta = _crear_guardia(cliente_admin, asp, turno_posta)
    assert respuesta.status_code == 400
    assert respuesta.json()["detail"] == "El ASP no está activo"


def test_fecha_demasiado_lejana(cliente_admin):
    asp, _, turno_posta = _preparar(cliente_admin)
    respuesta = _crear_guardia(cliente_admin, asp, turno_posta, fecha=fecha_futura(400))
    assert respuesta.status_code == 400
    assert "no puede superar un año" in respuesta.json()["detail"]


def test_turno_de_posta_inactiva(cliente_admin):
    asp, _, turno_posta = _preparar(cliente_admin)
    posta_id = cliente_admin.get(f"/api/v1/postas/{turno_posta['posta_id']}").json()["id"]
    cliente_admin.patch(f"/api/v1/postas/{posta_id}/estado", params={"activa": False})

    respuesta = _crear_guardia(cliente_admin, asp, turno_posta)
    assert respuesta.status_code == 400
    assert "no está activa" in respuesta.json()["detail"]


def test_cupo_del_turno(cliente_admin):
    asp, otro, turno_posta = _preparar(cliente_admin, requeridos=1)
    assert _crear_guardia(cliente_admin, asp, turno_posta).status_code == 201

    respuesta = _crear_guardia(cliente_admin, otro, turno_posta)
    assert respuesta.status_code == 400
    assert "máximo permitido: 1" in respuesta.json()["detail"]


def test_guardia_repetida_del_mismo_asp(cliente_admin):
    asp, _, turno_posta = _preparar(cliente_admin, requeridos=2)
    assert _crear_guardia(cliente_admin, asp, turno_posta).status_code == 201

    respuesta = _crear_guardia(cliente_admin, asp, turno_posta)
    assert respuesta.status_code == 409
    assert "mismo ASP, turno y fecha" in respuesta.json()["detail"]


def test_solapamiento_de_horarios_del_mismo_asp(cliente_admin):
    asp, _, _ = _preparar(
        cliente_admin,
        turnos=[
            turno("Diurno", "08:00:00", "20:00:00"),
            turno("Tarde", "14:00:00", "22:00:00"),
        ],
    )
    posta = cliente_admin.get("/api/v1/postas").json()["items"][0]
    detalle = cliente_admin.get(f"/api/v1/postas/{posta['id']}").json()
    diurno, tarde = detalle["turnos"]

    assert _crear_guardia(cliente_admin, asp, diurno).status_code == 201
    respuesta = _crear_guardia(cliente_admin, asp, tarde)
    assert respuesta.status_code == 409
    assert "se solapa" in respuesta.json()["detail"]


def test_crear_guardia_no_genera_producto_cartesiano(cliente_admin):
    asp, _, turno_posta = _preparar(cliente_admin)

    with warnings.catch_warnings(record=True) as avisos:
        warnings.simplefilter("always")
        assert _crear_guardia(cliente_admin, asp, turno_posta).status_code == 201

    assert not any("cartesian product" in str(aviso.message) for aviso in avisos)


def test_solape_con_guardia_del_dia_siguiente(cliente_admin):
    asp, _, _ = _preparar(
        cliente_admin,
        turnos=[
            turno("Noche", "22:00:00", "06:00:00"),
            turno("Mañana", "00:30:00", "08:30:00"),
        ],
    )
    posta = cliente_admin.get("/api/v1/postas").json()["items"][0]
    detalle = cliente_admin.get(f"/api/v1/postas/{posta['id']}").json()
    noche = next(t for t in detalle["turnos"] if t["nombre"] == "Noche")
    manana = next(t for t in detalle["turnos"] if t["nombre"] == "Mañana")

    assert (
        _crear_guardia(cliente_admin, asp, manana, fecha=fecha_futura(6)).status_code
        == 201
    )
    respuesta = _crear_guardia(cliente_admin, asp, noche, fecha=fecha_futura(5))
    assert respuesta.status_code == 409
    assert "se solapa" in respuesta.json()["detail"]


def test_turnos_que_no_se_solapan(cliente_admin):
    asp, _, _ = _preparar(
        cliente_admin,
        turnos=[
            turno("Diurno", "08:00:00", "14:00:00"),
            turno("Tarde", "14:00:00", "20:00:00"),
        ],
    )
    posta = cliente_admin.get("/api/v1/postas").json()["items"][0]
    detalle = cliente_admin.get(f"/api/v1/postas/{posta['id']}").json()
    diurno, tarde = detalle["turnos"]

    assert _crear_guardia(cliente_admin, asp, diurno).status_code == 201
    assert _crear_guardia(cliente_admin, asp, tarde).status_code == 201


def test_listar_guardias_con_filtros(cliente_admin):
    asp, otro, turno_posta = _preparar(cliente_admin, requeridos=2)
    _crear_guardia(cliente_admin, asp, turno_posta, fecha=fecha_futura(2))
    _crear_guardia(cliente_admin, otro, turno_posta, fecha=fecha_futura(2))

    por_fecha = cliente_admin.get(
        "/api/v1/guardias", params={"fecha": fecha_futura(2)}
    ).json()
    assert por_fecha["total"] == 2

    por_asp = cliente_admin.get(
        "/api/v1/guardias", params={"asp_id": asp["id"]}
    ).json()
    assert por_asp["total"] == 1
    assert por_asp["items"][0]["asp_id"] == asp["id"]

    por_posta = cliente_admin.get(
        "/api/v1/guardias", params={"posta_id": turno_posta["posta_id"]}
    ).json()
    assert por_posta["total"] == 2

    por_estado = cliente_admin.get(
        "/api/v1/guardias", params={"estado": "finalizada"}
    ).json()
    assert por_estado["total"] == 0


def test_flujo_completo_llegada_novedad_y_finalizacion(cliente_admin):
    asp, _, turno_posta = _preparar(cliente_admin)
    guardia = _crear_guardia(cliente_admin, asp, turno_posta).json()
    fecha = date.fromisoformat(guardia["fecha"])

    llegada = cliente_admin.patch(
        f"/api/v1/guardias/{guardia['id']}/confirmar-llegada",
        json={"hora_llegada": datetime.combine(fecha, datetime.min.time()).replace(hour=8, minute=15).isoformat()},
    )
    assert llegada.status_code == 200
    assert llegada.json()["estado"] == "activa"
    assert llegada.json()["tardanza_minutos"] == 15

    novedad = cliente_admin.post(
        f"/api/v1/guardias/{guardia['id']}/novedades",
        json={
            "tipo": "entrega_recepcion",
            "descripcion": "Entrega sin novedades",
            "severidad": "baja",
        },
    )
    assert novedad.status_code == 201

    fin = cliente_admin.patch(
        f"/api/v1/guardias/{guardia['id']}/finalizar",
        json={"hora_fin_real": datetime.combine(fecha, datetime.min.time()).replace(hour=20).isoformat()},
    )
    assert fin.status_code == 200
    assert fin.json()["estado"] == "finalizada"


def test_no_se_puede_finalizar_sin_entrega_recepcion(cliente_admin):
    asp, _, turno_posta = _preparar(cliente_admin)
    guardia = _crear_guardia(cliente_admin, asp, turno_posta).json()
    fecha = date.fromisoformat(guardia["fecha"])

    cliente_admin.patch(
        f"/api/v1/guardias/{guardia['id']}/confirmar-llegada",
        json={"hora_llegada": datetime.combine(fecha, datetime.min.time()).replace(hour=8).isoformat()},
    )

    respuesta = cliente_admin.patch(
        f"/api/v1/guardias/{guardia['id']}/finalizar",
        json={"hora_fin_real": datetime.combine(fecha, datetime.min.time()).replace(hour=20).isoformat()},
    )
    assert respuesta.status_code == 400
    assert "entrega-recepción" in respuesta.json()["detail"]


def test_novedades_solo_en_guardias_activas(cliente_admin):
    asp, _, turno_posta = _preparar(cliente_admin)
    guardia = _crear_guardia(cliente_admin, asp, turno_posta).json()

    respuesta = cliente_admin.post(
        f"/api/v1/guardias/{guardia['id']}/novedades",
        json={"tipo": "incidente", "descripcion": "Prueba"},
    )
    assert respuesta.status_code == 400
    assert "guardias activas" in respuesta.json()["detail"]


def test_confirmar_llegada_acepta_hora_con_zona_horaria(cliente_admin):
    asp, _, turno_posta = _preparar(cliente_admin)
    guardia = _crear_guardia(cliente_admin, asp, turno_posta).json()
    fecha = date.fromisoformat(guardia["fecha"])
    llegada = datetime.combine(fecha, datetime.min.time()).replace(
        hour=8, minute=15, tzinfo=timezone.utc
    )

    respuesta = cliente_admin.patch(
        f"/api/v1/guardias/{guardia['id']}/confirmar-llegada",
        json={"hora_llegada": llegada.isoformat()},
    )
    assert respuesta.status_code == 200
    assert respuesta.json()["tardanza_minutos"] == 15


def test_llegada_fuera_de_rango_horario(cliente_admin):
    asp, _, turno_posta = _preparar(cliente_admin)
    guardia = _crear_guardia(cliente_admin, asp, turno_posta).json()
    fecha = date.fromisoformat(guardia["fecha"])

    respuesta = cliente_admin.patch(
        f"/api/v1/guardias/{guardia['id']}/confirmar-llegada",
        json={
            "hora_llegada": datetime.combine(fecha, datetime.min.time())
            .replace(hour=8)
            .__add__(timedelta(days=2))
            .isoformat()
        },
    )
    assert respuesta.status_code == 400
    assert "24 horas" in respuesta.json()["detail"]


def test_marcar_ausente(cliente_admin):
    asp, _, turno_posta = _preparar(cliente_admin)
    guardia = _crear_guardia(cliente_admin, asp, turno_posta).json()

    respuesta = cliente_admin.patch(
        f"/api/v1/guardias/{guardia['id']}/ausente",
        json={"motivo_ausencia": "Enfermedad"},
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "ausente"
    assert cuerpo["motivo_ausencia"] == "Enfermedad"

    repetida = cliente_admin.patch(
        f"/api/v1/guardias/{guardia['id']}/ausente", json={"motivo_ausencia": "Otra"}
    )
    assert repetida.status_code == 400


def test_cancelar_guardia(cliente_admin):
    asp, _, turno_posta = _preparar(cliente_admin)
    guardia = _crear_guardia(cliente_admin, asp, turno_posta).json()

    respuesta = cliente_admin.patch(
        f"/api/v1/guardias/{guardia['id']}/cancelar", json={"motivo": "Sin personal"}
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "cancelada"
    assert cuerpo["observaciones"] == "CANCELADA: Sin personal"

    # La guardia cancelada no se puede volver a modificar.
    modificacion = cliente_admin.patch(
        f"/api/v1/guardias/{guardia['id']}", json={"observaciones": "x"}
    )
    assert modificacion.status_code == 400


def test_sustituir_asp_de_una_guardia_planificada(cliente_admin):
    asp, otro, turno_posta = _preparar(cliente_admin)
    guardia = _crear_guardia(cliente_admin, asp, turno_posta).json()

    respuesta = cliente_admin.patch(
        f"/api/v1/guardias/{guardia['id']}", json={"asp_id": otro["id"]}
    )
    assert respuesta.status_code == 200
    assert respuesta.json()["asp_id"] == otro["id"]


def test_sustituto_inexistente(cliente_admin):
    asp, _, turno_posta = _preparar(cliente_admin)
    guardia = _crear_guardia(cliente_admin, asp, turno_posta).json()

    respuesta = cliente_admin.patch(
        f"/api/v1/guardias/{guardia['id']}", json={"asp_id": 999}
    )
    assert respuesta.status_code == 400
    assert "no existe o no está activo" in respuesta.json()["detail"]


def test_obtener_guardia_inexistente(cliente_admin):
    assert cliente_admin.get("/api/v1/guardias/999").status_code == 404


def test_novedad_con_descripcion_vacia(cliente_admin):
    asp, _, turno_posta = _preparar(cliente_admin)
    guardia = _crear_guardia(cliente_admin, asp, turno_posta).json()
    respuesta = cliente_admin.post(
        f"/api/v1/guardias/{guardia['id']}/novedades",
        json={"tipo": "incidente", "descripcion": ""},
    )
    assert respuesta.status_code == 422
