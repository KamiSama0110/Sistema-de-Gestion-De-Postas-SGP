"""Pruebas de los planes mensuales de guardia de cuadro."""

from datetime import date, timedelta

from fabricas import (
    CI_MASCULINO,
    crear_cargo,
    crear_cuadro,
    crear_franja,
    crear_plan,
)


def _mes_futuro(dias=60):
    referencia = date.today() + timedelta(days=dias)
    return referencia.year, referencia.month


def _dia_del_mes(anio, mes, dia_semana=0):
    """Primer día del mes que cae en el día de la semana indicado."""
    actual = date(anio, mes, 1)
    while actual.weekday() != dia_semana:
        actual += timedelta(days=1)
    return actual


def _contexto(cliente, bd, dia_semana=0, sexo_permitido="masculino", sin_finde=False):
    cargo = crear_cargo(cliente, nombre="Oficial", ambito="cuadro")
    cuadro = crear_cuadro(
        cliente,
        cargo_id=cargo["id"],
        ci=CI_MASCULINO,
        sexo="masculino",
        sin_guardia_vie_dom=sin_finde,
    )
    franja = crear_franja(
        bd,
        nombre="Diurna",
        hora_inicio="08:00",
        hora_fin="20:00",
        dias_semana=[dia_semana],
        sexo_permitido=sexo_permitido,
    )
    anio, mes = _mes_futuro()
    fecha = _dia_del_mes(anio, mes, dia_semana)
    return cuadro, franja, anio, mes, fecha


def test_crear_plan(cliente_admin):
    anio, mes = _mes_futuro()
    plan = crear_plan(cliente_admin, anio=anio, mes=mes, observaciones="Primer plan")
    assert plan["estado"] == "borrador"
    assert plan["generado_automaticamente"] is False
    assert plan["observaciones"] == "Primer plan"


def test_plan_duplicado_para_el_mismo_mes(cliente_admin):
    anio, mes = _mes_futuro()
    crear_plan(cliente_admin, anio=anio, mes=mes)
    respuesta = cliente_admin.post(
        "/api/v1/planes-guardia-cuadro", json={"anio": anio, "mes": mes}
    )
    assert respuesta.status_code == 409
    assert respuesta.json()["detail"] == "Ya existe un plan para ese mes"


def test_mes_invalido(cliente_admin):
    respuesta = cliente_admin.post(
        "/api/v1/planes-guardia-cuadro", json={"anio": 2026, "mes": 13}
    )
    assert respuesta.status_code == 422


def test_listar_planes_con_filtros(cliente_admin):
    anio, mes = _mes_futuro()
    crear_plan(cliente_admin, anio=anio, mes=mes)

    listado = cliente_admin.get(
        "/api/v1/planes-guardia-cuadro", params={"anio": anio, "mes": mes}
    ).json()
    assert listado["total"] == 1
    assert listado["items"][0]["cantidad_guardias"] == 0
    assert listado["items"][0]["estado"] == "borrador"

    vacio = cliente_admin.get(
        "/api/v1/planes-guardia-cuadro", params={"anio": anio + 5}
    ).json()
    assert vacio["total"] == 0


def test_obtener_plan_inexistente(cliente_admin):
    assert cliente_admin.get("/api/v1/planes-guardia-cuadro/999").status_code == 404


def test_no_se_envia_un_plan_sin_guardias(cliente_admin):
    plan = crear_plan(cliente_admin, *_mes_futuro())
    respuesta = cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/enviar"
    )
    assert respuesta.status_code == 400
    assert respuesta.json()["detail"] == "El plan no tiene guardias asignadas"


def test_asignar_guardia_al_plan(cliente_admin, bd):
    cuadro, franja, anio, mes, fecha = _contexto(cliente_admin, bd)
    plan = crear_plan(cliente_admin, anio=anio, mes=mes)

    respuesta = cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/guardias",
        json={
            "cuadro_id": cuadro["id"],
            "franja_id": franja.id,
            "fecha": fecha.isoformat(),
        },
    )
    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["estado"] == "planificada"
    assert cuerpo["fecha"] == fecha.isoformat()


def test_fecha_fuera_del_mes_del_plan(cliente_admin, bd):
    cuadro, franja, anio, mes, fecha = _contexto(cliente_admin, bd)
    plan = crear_plan(cliente_admin, anio=anio, mes=mes)
    otra_fecha = fecha + timedelta(days=40)

    respuesta = cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/guardias",
        json={
            "cuadro_id": cuadro["id"],
            "franja_id": franja.id,
            "fecha": otra_fecha.isoformat(),
        },
    )
    assert respuesta.status_code == 409
    assert respuesta.json()["detail"] == "La fecha no corresponde al mes del plan"


def test_franja_que_no_aplica_ese_dia(cliente_admin, bd):
    cuadro, franja, anio, mes, fecha = _contexto(cliente_admin, bd, dia_semana=0)
    plan = crear_plan(cliente_admin, anio=anio, mes=mes)
    fecha_incorrecta = fecha + timedelta(days=1)

    respuesta = cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/guardias",
        json={
            "cuadro_id": cuadro["id"],
            "franja_id": franja.id,
            "fecha": fecha_incorrecta.isoformat(),
        },
    )
    assert respuesta.status_code == 409
    assert "no aplica ese día" in respuesta.json()["detail"]


def test_sexo_del_cuadro_que_no_coincide_con_la_franja(cliente_admin, bd):
    cargo = crear_cargo(cliente_admin, nombre="Oficial", ambito="cuadro")
    cuadro = crear_cuadro(
        cliente_admin, cargo_id=cargo["id"], ci=CI_MASCULINO, sexo="masculino"
    )
    franja = crear_franja(bd, nombre="Femenina", sexo_permitido="femenino")
    anio, mes = _mes_futuro()
    fecha = _dia_del_mes(anio, mes, 0)
    plan = crear_plan(cliente_admin, anio=anio, mes=mes)

    respuesta = cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/guardias",
        json={
            "cuadro_id": cuadro["id"],
            "franja_id": franja.id,
            "fecha": fecha.isoformat(),
        },
    )
    assert respuesta.status_code == 409
    assert respuesta.json()["detail"] == "El sexo del cuadro no coincide con la franja"


def test_feriado_bloquea_la_asignacion(cliente_admin, bd):
    cuadro, franja, anio, mes, fecha = _contexto(cliente_admin, bd)
    plan = crear_plan(cliente_admin, anio=anio, mes=mes)
    cliente_admin.post(
        "/api/v1/feriados", json={"fecha": fecha.isoformat(), "descripcion": "Feriado"}
    )

    respuesta = cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/guardias",
        json={
            "cuadro_id": cuadro["id"],
            "franja_id": franja.id,
            "fecha": fecha.isoformat(),
        },
    )
    assert respuesta.status_code == 409
    assert respuesta.json()["detail"] == "Día feriado"


def test_cuadro_sin_guardias_de_viernes_a_domingo(cliente_admin, bd):
    cuadro, franja, anio, mes, fecha = _contexto(
        cliente_admin, bd, dia_semana=4, sin_finde=True
    )
    plan = crear_plan(cliente_admin, anio=anio, mes=mes)

    respuesta = cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/guardias",
        json={
            "cuadro_id": cuadro["id"],
            "franja_id": franja.id,
            "fecha": fecha.isoformat(),
        },
    )
    assert respuesta.status_code == 409
    assert "viernes a domingo" in respuesta.json()["detail"]


def test_franja_ya_ocupada_ese_dia(cliente_admin, bd):
    cuadro, franja, anio, mes, fecha = _contexto(cliente_admin, bd)
    plan = crear_plan(cliente_admin, anio=anio, mes=mes)
    cuerpo = {
        "cuadro_id": cuadro["id"],
        "franja_id": franja.id,
        "fecha": fecha.isoformat(),
    }
    assert (
        cliente_admin.post(
            f"/api/v1/planes-guardia-cuadro/{plan['id']}/guardias", json=cuerpo
        ).status_code
        == 201
    )

    respuesta = cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/guardias", json=cuerpo
    )
    assert respuesta.status_code == 409
    assert respuesta.json()["detail"] == "La franja ya está ocupada ese día"


def test_limite_mensual_por_cuadro(cliente_admin, bd):
    from app.core.config import settings

    cargo = crear_cargo(cliente_admin, nombre="Oficial", ambito="cuadro")
    cuadro = crear_cuadro(
        cliente_admin, cargo_id=cargo["id"], ci=CI_MASCULINO, sexo="masculino"
    )
    franja = crear_franja(bd, nombre="Diurna", dias_semana=[0], sexo_permitido="masculino")
    anio, mes = _mes_futuro()
    plan = crear_plan(cliente_admin, anio=anio, mes=mes)
    fecha = _dia_del_mes(anio, mes, 0)

    assert (
        cliente_admin.post(
            f"/api/v1/planes-guardia-cuadro/{plan['id']}/guardias",
            json={
                "cuadro_id": cuadro["id"],
                "franja_id": franja.id,
                "fecha": fecha.isoformat(),
            },
        ).status_code
        == 201
    )

    segunda = fecha + timedelta(days=7)
    respuesta = cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/guardias",
        json={
            "cuadro_id": cuadro["id"],
            "franja_id": franja.id,
            "fecha": segunda.isoformat(),
        },
    )
    assert respuesta.status_code == 409
    assert f"{settings.MAX_GUARDIAS_CUADRO_POR_MES} guardia" in respuesta.json()["detail"]


def test_flujo_de_aprobacion(cliente_admin, bd):
    cuadro, franja, anio, mes, fecha = _contexto(cliente_admin, bd)
    plan = crear_plan(cliente_admin, anio=anio, mes=mes)
    cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/guardias",
        json={
            "cuadro_id": cuadro["id"],
            "franja_id": franja.id,
            "fecha": fecha.isoformat(),
        },
    )

    enviado = cliente_admin.post(f"/api/v1/planes-guardia-cuadro/{plan['id']}/enviar")
    assert enviado.status_code == 200
    assert enviado.json()["estado"] == "pendiente_aprobacion"

    aprobado = cliente_admin.post(f"/api/v1/planes-guardia-cuadro/{plan['id']}/aprobar")
    assert aprobado.status_code == 200
    assert aprobado.json()["estado"] == "aprobado"

    # Un plan aprobado ya no admite cambios en sus datos ni nuevas guardias.
    modificacion = cliente_admin.patch(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}", json={"observaciones": "x"}
    )
    assert modificacion.status_code == 400

    nueva_guardia = cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/guardias",
        json={
            "cuadro_id": cuadro["id"],
            "franja_id": franja.id,
            "fecha": fecha.isoformat(),
        },
    )
    assert nueva_guardia.status_code == 400
    assert "aprobado" in nueva_guardia.json()["detail"]


def test_flujo_de_rechazo_y_reapertura(cliente_admin, bd):
    cuadro, franja, anio, mes, fecha = _contexto(cliente_admin, bd)
    plan = crear_plan(cliente_admin, anio=anio, mes=mes, observaciones="Inicial")
    cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/guardias",
        json={
            "cuadro_id": cuadro["id"],
            "franja_id": franja.id,
            "fecha": fecha.isoformat(),
        },
    )
    cliente_admin.post(f"/api/v1/planes-guardia-cuadro/{plan['id']}/enviar")

    rechazado = cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/rechazar",
        json={"motivo": "Faltan personas"},
    )
    assert rechazado.status_code == 200
    cuerpo = rechazado.json()
    assert cuerpo["estado"] == "rechazado"
    assert "Rechazado: Faltan personas" in cuerpo["observaciones"]

    modificacion = cliente_admin.patch(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}", json={"observaciones": "x"}
    )
    assert modificacion.status_code == 400

    reabierto = cliente_admin.post(f"/api/v1/planes-guardia-cuadro/{plan['id']}/reabrir")
    assert reabierto.status_code == 200
    assert reabierto.json()["estado"] == "borrador"


def test_transicion_invalida(cliente_admin):
    plan = crear_plan(cliente_admin, *_mes_futuro())
    respuesta = cliente_admin.post(f"/api/v1/planes-guardia-cuadro/{plan['id']}/aprobar")
    assert respuesta.status_code == 400
    assert "No se puede transicionar" in respuesta.json()["detail"]


def test_eliminar_plan_en_borrador(cliente_admin):
    plan = crear_plan(cliente_admin, *_mes_futuro())
    respuesta = cliente_admin.delete(f"/api/v1/planes-guardia-cuadro/{plan['id']}")
    assert respuesta.status_code == 204
    assert cliente_admin.get("/api/v1/planes-guardia-cuadro").json()["total"] == 0


def test_no_se_elimina_un_plan_aprobado(cliente_admin, bd):
    cuadro, franja, anio, mes, fecha = _contexto(cliente_admin, bd)
    plan = crear_plan(cliente_admin, anio=anio, mes=mes)
    cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/guardias",
        json={
            "cuadro_id": cuadro["id"],
            "franja_id": franja.id,
            "fecha": fecha.isoformat(),
        },
    )
    cliente_admin.post(f"/api/v1/planes-guardia-cuadro/{plan['id']}/enviar")
    cliente_admin.post(f"/api/v1/planes-guardia-cuadro/{plan['id']}/aprobar")

    respuesta = cliente_admin.delete(f"/api/v1/planes-guardia-cuadro/{plan['id']}")
    assert respuesta.status_code == 400
    assert respuesta.json()["detail"] == "Solo se puede eliminar un plan en estado borrador"


def test_calendario_del_plan(cliente_admin, bd):
    cuadro, franja, anio, mes, fecha = _contexto(cliente_admin, bd)
    plan = crear_plan(cliente_admin, anio=anio, mes=mes)
    cliente_admin.post(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/guardias",
        json={
            "cuadro_id": cuadro["id"],
            "franja_id": franja.id,
            "fecha": fecha.isoformat(),
        },
    )

    respuesta = cliente_admin.get(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/calendario"
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["anio"] == anio
    assert cuerpo["mes"] == mes
    assert len(cuerpo["dias"]) >= 28
    dia = next(d for d in cuerpo["dias"] if d["fecha"] == fecha.isoformat())
    franja_asignada = next(f for f in dia["franjas"] if f["franja_id"] == franja.id)
    assert franja_asignada["aplica"] is True
    assert franja_asignada["guardia"]["cuadro_id"] == cuadro["id"]
    assert cuerpo["resumen"]["cubiertos"] >= 1


def test_candidatos_del_plan(cliente_admin, bd):
    cuadro, franja, anio, mes, fecha = _contexto(cliente_admin, bd)
    plan = crear_plan(cliente_admin, anio=anio, mes=mes)

    respuesta = cliente_admin.get(
        f"/api/v1/planes-guardia-cuadro/{plan['id']}/candidatos",
        params={"franja_id": franja.id, "fecha": fecha.isoformat()},
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert any(c["cuadro_id"] == cuadro["id"] for c in cuerpo["elegibles"])
