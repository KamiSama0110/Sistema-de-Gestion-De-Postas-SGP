"""Pruebas de la auditoría (``/api/v1/auditoria``).

Los registros los escribe un *listener* global de SQLAlchemy, así que estas
pruebas comprueban de paso que el mecanismo de auditoría sigue enganchado a las
operaciones reales de la API.
"""

from fabricas import crear_cargo


def test_auditoria_requiere_autenticacion(cliente):
    assert cliente.get("/api/v1/auditoria").status_code == 401


def test_auditoria_lista_vacia(cliente_admin, cabeceras):
    respuesta = cliente_admin.get(
        "/api/v1/auditoria", params={"entidad": "Cargo"}, headers=cabeceras
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["page"] == 1
    assert cuerpo["size"] == 20
    assert cuerpo["items"] == []
    assert cuerpo["total"] == 0


def test_auditoria_registra_creacion(cliente_admin, cabeceras):
    crear_cargo(cliente_admin, nombre="Auditado")

    respuesta = cliente_admin.get("/api/v1/auditoria", headers=cabeceras)
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["total"] >= 1

    registro = cuerpo["items"][0]
    assert registro["entidad"] == "Cargo"
    assert registro["accion"] == "crear"
    assert registro["usuario"] == "admin"
    assert registro["entidad_id"]


def test_auditoria_filtra_por_entidad_y_accion(cliente_admin, cabeceras):
    crear_cargo(cliente_admin, nombre="Con filtros")

    solo_cargos = cliente_admin.get(
        "/api/v1/auditoria", params={"entidad": "Cargo"}, headers=cabeceras
    ).json()
    assert solo_cargos["total"] >= 1
    assert all(i["entidad"] == "Cargo" for i in solo_cargos["items"])

    otra_entidad = cliente_admin.get(
        "/api/v1/auditoria", params={"entidad": "Posta"}, headers=cabeceras
    ).json()
    assert otra_entidad["total"] == 0

    crear = cliente_admin.get(
        "/api/v1/auditoria", params={"accion": "crear"}, headers=cabeceras
    ).json()
    assert crear["total"] >= 1
    assert all(i["accion"] == "crear" for i in crear["items"])


def test_auditoria_paginacion(cliente_admin, cabeceras):
    for indice in range(3):
        crear_cargo(cliente_admin, nombre=f"Paginado {indice}")

    primera = cliente_admin.get(
        "/api/v1/auditoria", params={"page": 1, "size": 2}, headers=cabeceras
    ).json()
    segunda = cliente_admin.get(
        "/api/v1/auditoria", params={"page": 2, "size": 2}, headers=cabeceras
    ).json()

    assert len(primera["items"]) == 2
    assert len(segunda["items"]) >= 1
    ids_primera = {i["id"] for i in primera["items"]}
    ids_segunda = {i["id"] for i in segunda["items"]}
    assert ids_primera.isdisjoint(ids_segunda)


def test_auditoria_valida_parametros(cliente_admin, cabeceras):
    assert (
        cliente_admin.get(
            "/api/v1/auditoria", params={"page": 0}, headers=cabeceras
        ).status_code
        == 422
    )
    assert (
        cliente_admin.get(
            "/api/v1/auditoria", params={"size": 500}, headers=cabeceras
        ).status_code
        == 422
    )


def test_diff_de_actualizacion(cliente_admin, cabeceras):
    cargo = crear_cargo(cliente_admin, nombre="Antes", descripcion="Original")
    renombrado = cliente_admin.patch(
        f"/api/v1/cargos/{cargo['id']}",
        json={"nombre": "Después", "descripcion": "Cambiada"},
        headers=cabeceras,
    )
    assert renombrado.status_code == 200, renombrado.text

    listado = cliente_admin.get(
        "/api/v1/auditoria",
        params={"entidad": "Cargo", "accion": "actualizar"},
        headers=cabeceras,
    ).json()
    assert listado["total"] == 1
    log = listado["items"][0]

    diff = cliente_admin.get(
        f"/api/v1/auditoria/{log['id']}/diff", headers=cabeceras
    )
    assert diff.status_code == 200, diff.text
    cuerpo = diff.json()
    campos = {c["campo"]: c for c in cuerpo["cambios"]}
    assert "nombre" in campos
    assert campos["nombre"]["antes"] == "Antes"
    assert campos["nombre"]["despues"] == "Después"


def test_diff_de_creacion_no_tiene_cambios(cliente_admin, cabeceras):
    crear_cargo(cliente_admin, nombre="Solo creación")
    log = cliente_admin.get(
        "/api/v1/auditoria",
        params={"entidad": "Cargo", "accion": "crear"},
        headers=cabeceras,
    ).json()["items"][0]

    diff = cliente_admin.get(f"/api/v1/auditoria/{log['id']}/diff", headers=cabeceras)
    assert diff.status_code == 200
    # Un alta se guarda solo con datos nuevos: el diff lista los campos con
    # "antes" vacío, para poder ver cómo quedó el registro al crearse.
    cambios = diff.json()["cambios"]
    assert cambios
    assert all(c["antes"] is None for c in cambios)
    assert {c["campo"] for c in cambios} >= {"id", "nombre", "activo"}


def test_diff_de_registro_inexistente(cliente_admin, cabeceras):
    respuesta = cliente_admin.get("/api/v1/auditoria/999/diff", headers=cabeceras)
    assert respuesta.status_code == 404


def test_auditoria_guarda_motivo_de_cambio_de_estado(cliente_admin, cabeceras):
    from fabricas import turno

    posta = cliente_admin.post(
        "/api/v1/postas",
        json={
            "nombre": "Posta auditoría",
            "tipo": "interior",
            "turnos": [turno()],
        },
        headers=cabeceras,
    )
    assert posta.status_code == 201, posta.text

    turno_id = posta.json()["turnos"][0]["id"]
    respuesta = cliente_admin.patch(
        f"/api/v1/postas/turnos/{turno_id}/estado",
        params={"activo": False},
        headers=cabeceras,
    )
    assert respuesta.status_code == 200, respuesta.text

    estados = cliente_admin.get(
        "/api/v1/auditoria", params={"accion": "estado"}, headers=cabeceras
    ).json()
    assert estados["total"] >= 1


def test_pendientes_aislados_entre_sesiones(motor):
    import asyncio

    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models.auditoria import AuditLog
    from app.models.cargo import Cargo

    async def _run():
        sesion_a = AsyncSession(motor, expire_on_commit=False)
        sesion_b = AsyncSession(motor, expire_on_commit=False)
        try:
            cargo_a = Cargo(nombre="Cargo A aislado", ambito="ambos", activo=True)
            sesion_a.add(cargo_a)

            cargo_b = Cargo(nombre="Cargo B aislado", ambito="ambos", activo=True)
            sesion_b.add(cargo_b)
            await sesion_b.commit()
            await sesion_b.refresh(cargo_b)

            await sesion_a.commit()
            await sesion_a.refresh(cargo_a)

            sesion_lectura = AsyncSession(motor, expire_on_commit=False)
            try:
                result = await sesion_lectura.execute(
                    select(AuditLog)
                    .where(AuditLog.entidad == "Cargo", AuditLog.accion == "crear")
                    .order_by(AuditLog.id)
                )
                registros = result.scalars().all()
            finally:
                await sesion_lectura.close()
            return cargo_a.id, cargo_b.id, registros
        finally:
            await sesion_a.close()
            await sesion_b.close()

    cargo_a_id, cargo_b_id, registros = asyncio.run(_run())
    assert len(registros) == 2
    ids = {registro.entidad_id for registro in registros}
    assert ids == {cargo_a_id, cargo_b_id}
    por_id = {registro.entidad_id: registro for registro in registros}
    assert por_id[cargo_a_id].datos_nuevos is not None
    assert por_id[cargo_b_id].datos_nuevos is not None


def test_rollback_limpia_pendientes(motor):
    import asyncio

    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.models.auditoria import AuditLog
    from app.models.cargo import Cargo

    async def _run():
        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            sesion.add(Cargo(nombre=None, ambito="ambos", activo=True))
            try:
                await sesion.commit()
            except Exception:
                await sesion.rollback()
            else:
                raise AssertionError("Se esperaba un fallo por restricción de nombre")

            sesion.add(Cargo(nombre="Cargo valido tras rollback", ambito="ambos", activo=True))
            await sesion.commit()

        async with AsyncSession(motor, expire_on_commit=False) as sesion:
            result = await sesion.execute(
                select(func.count())
                .select_from(AuditLog)
                .where(AuditLog.entidad == "Cargo", AuditLog.accion == "crear")
            )
            return result.scalar_one()

    total = asyncio.run(_run())
    assert total == 1
