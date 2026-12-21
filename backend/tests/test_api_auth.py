"""Pruebas de autenticación: login, refresh, logout y cambio de contraseña."""

from datetime import UTC, datetime, timedelta

from conftest import CLAVE_ADMIN
from fabricas import CI_MASCULINO, crear_cargo, crear_cuadro
from app.core.security import create_access_token
from app.models.usuario import Usuario


def _login(cliente, username="admin", password=CLAVE_ADMIN):
    return cliente.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )


def test_login_correcto_devuelve_tokens(cliente, admin):
    respuesta = _login(cliente)
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["token_type"] == "bearer"
    assert cuerpo["access_token"]
    assert cuerpo["refresh_token"]


def test_login_con_password_incorrecta(cliente, admin):
    respuesta = _login(cliente, password="otra-clave")
    assert respuesta.status_code == 401
    assert respuesta.json()["detail"] == "Usuario o contraseña incorrectos"


def test_login_con_usuario_inexistente(cliente, admin):
    respuesta = _login(cliente, username="fantasma")
    assert respuesta.status_code == 401


def test_login_de_usuario_inactivo(cliente, admin, bd, hash_admin):
    bd.agregar(
        Usuario(
            username="inactivo",
            hashed_password=hash_admin,
            rol="admin",
            activo=False,
        )
    )
    respuesta = _login(cliente, username="inactivo")
    assert respuesta.status_code == 401


def test_me_devuelve_datos_del_usuario(cliente, admin):
    token = _login(cliente).json()["access_token"]
    respuesta = cliente.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["username"] == "admin"
    assert cuerpo["rol"] == "admin"
    assert cuerpo["activo"] is True


def test_me_rechaza_token_invalido(cliente, admin):
    respuesta = cliente.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer no-es-un-token"}
    )
    assert respuesta.status_code == 401


def test_me_rechaza_usuario_inactivo(cliente, admin, bd, hash_admin):
    bd.agregar(
        Usuario(
            username="bloqueado",
            hashed_password=hash_admin,
            rol="admin",
            activo=False,
        )
    )
    token = create_access_token({"sub": "bloqueado"})
    respuesta = cliente.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert respuesta.status_code == 401
    assert respuesta.json()["detail"] == "Usuario no encontrado o inactivo"


def test_refresh_rota_el_token(cliente, admin):
    tokens = _login(cliente).json()

    respuesta = cliente.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert respuesta.status_code == 200
    nuevos = respuesta.json()
    assert nuevos["refresh_token"] != tokens["refresh_token"]

    # El refresh anterior ya no sirve.
    repetido = cliente.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert repetido.status_code == 401
    assert "sesión expiró" in repetido.json()["detail"]


def test_refresh_con_token_desconocido(cliente, admin):
    respuesta = cliente.post(
        "/api/v1/auth/refresh", json={"refresh_token": "token-inventado"}
    )
    assert respuesta.status_code == 401


def test_refresh_de_usuario_inactivo(cliente, admin, bd, hash_admin):
    usuario = bd.agregar(
        Usuario(
            username="temporal",
            hashed_password=hash_admin,
            rol="admin",
            activo=True,
        )
    )
    tokens = _login(cliente, username="temporal").json()

    def _desactivar(sesion):
        from sqlalchemy import select

        async def _run(s):
            resultado = await s.execute(select(Usuario).where(Usuario.id == usuario.id))
            resultado.scalar_one().activo = False

        return _run(sesion)

    bd.ejecutar(_desactivar)

    respuesta = cliente.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert respuesta.status_code == 401
    assert respuesta.json()["detail"] == "Usuario no encontrado o inactivo"


def test_refresh_rechaza_cuadro_desactivado(cliente_admin, bd, hash_admin):
    cargo = crear_cargo(cliente_admin)
    cuadro = crear_cuadro(cliente_admin, cargo_id=cargo["id"])
    bd.agregar(
        Usuario(
            username="cuadro.refresh",
            hashed_password=hash_admin,
            rol="cuadro",
            cuadro_id=cuadro["id"],
            activo=True,
        )
    )
    tokens = _login(cliente_admin, username="cuadro.refresh").json()

    def _desactivar(sesion):
        from sqlalchemy import select

        from app.models.cuadro import Cuadro

        async def _run(s):
            resultado = await s.execute(select(Cuadro).where(Cuadro.id == cuadro["id"]))
            resultado.scalar_one().activo = False

        return _run(sesion)

    bd.ejecutar(_desactivar)

    respuesta = cliente_admin.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert respuesta.status_code == 401
    assert respuesta.json()["detail"] == "Usuario no encontrado o inactivo"


def test_reset_password_invalida_access_token(cliente, admin, bd):
    token = _login(cliente).json()["access_token"]

    def _reset(sesion):
        from crear_admin import asegurar_admin

        async def _run(s):
            await asegurar_admin(
                s, username="admin", password=CLAVE_ADMIN, reset_password=True
            )

        return _run(sesion)

    bd.ejecutar(_reset)

    respuesta = cliente.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert respuesta.status_code == 401


def test_logout_revoca_el_access_token(cliente, admin):
    tokens = _login(cliente).json()
    cabeceras = {"Authorization": f"Bearer {tokens['access_token']}"}

    salida = cliente.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers=cabeceras,
    )
    assert salida.status_code == 200

    despues = cliente.get("/api/v1/auth/me", headers=cabeceras)
    assert despues.status_code == 401
    assert despues.json()["detail"] == "La sesión fue cerrada. Inicie sesión de nuevo"

    # El refresh token también quedó revocado.
    intento = cliente.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert intento.status_code == 401


def test_logout_no_revoca_refresh_de_otro_usuario(cliente_admin, bd, hash_admin):
    cargo = crear_cargo(cliente_admin)
    cuadro = crear_cuadro(cliente_admin, cargo_id=cargo["id"])
    bd.agregar(
        Usuario(
            username="cuadro.ajeno",
            hashed_password=hash_admin,
            rol="cuadro",
            cuadro_id=cuadro["id"],
            activo=True,
        )
    )
    ajeno = _login(cliente_admin, username="cuadro.ajeno").json()

    salida = cliente_admin.post(
        "/api/v1/auth/logout", json={"refresh_token": ajeno["refresh_token"]}
    )
    assert salida.status_code == 403

    seguible = cliente_admin.post(
        "/api/v1/auth/refresh", json={"refresh_token": ajeno["refresh_token"]}
    )
    assert seguible.status_code == 200


def test_cuerpo_chunked_demasiado_grande_es_rechazado(cliente_admin):
    def generador():
        for _ in range(3):
            yield b"x" * (1024 * 1024)

    respuesta = cliente_admin.post(
        "/api/v1/cargos",
        content=generador(),
        headers={"Content-Type": "application/json"},
    )
    assert respuesta.status_code == 413


def test_cambiar_contrasena_con_actual_incorrecta(cliente, admin):
    tokens = _login(cliente).json()
    respuesta = cliente.patch(
        "/api/v1/auth/cambiar-contrasena",
        json={"password_actual": "no-es", "password_nueva": "NuevaClave123"},
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert respuesta.status_code == 400


def test_cambiar_contrasena_y_entrar_con_la_nueva(cliente, admin):
    tokens = _login(cliente).json()
    respuesta = cliente.patch(
        "/api/v1/auth/cambiar-contrasena",
        json={"password_actual": CLAVE_ADMIN, "password_nueva": "NuevaClave123"},
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert respuesta.status_code == 200

    assert _login(cliente, password=CLAVE_ADMIN).status_code == 401
    assert _login(cliente, password="NuevaClave123").status_code == 200


def test_cambiar_contrasena_rechaza_clave_debil(cliente, admin):
    token = _login(cliente).json()["access_token"]
    respuesta = cliente.patch(
        "/api/v1/auth/cambiar-contrasena",
        json={"password_actual": CLAVE_ADMIN, "password_nueva": "corta"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert respuesta.status_code == 422


def test_cambiar_contrasena_rechaza_password_demo(cliente, admin):
    token = _login(cliente).json()["access_token"]
    respuesta = cliente.patch(
        "/api/v1/auth/cambiar-contrasena",
        json={"password_actual": CLAVE_ADMIN, "password_nueva": "admin1234"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert respuesta.status_code == 422


def test_cuadro_inactivo_no_puede_entrar(cliente_admin, bd, hash_admin):
    cargo = crear_cargo(cliente_admin)
    cuadro = crear_cuadro(cliente_admin, cargo_id=cargo["id"])

    def _desactivar(sesion):
        from sqlalchemy import select

        from app.models.cuadro import Cuadro

        async def _run(s):
            resultado = await s.execute(select(Cuadro).where(Cuadro.id == cuadro["id"]))
            resultado.scalar_one().activo = False

        return _run(sesion)

    bd.ejecutar(_desactivar)
    bd.agregar(
        Usuario(
            username="cuadro.inactivo",
            hashed_password=hash_admin,
            rol="cuadro",
            cuadro_id=cuadro["id"],
            activo=True,
        )
    )

    respuesta = _login(cliente_admin, username="cuadro.inactivo")
    assert respuesta.status_code == 401


def test_admin_no_puede_usar_endpoints_de_cuadro(cliente_admin, admin):
    respuesta = cliente_admin.get("/api/v1/mis-guardias")
    assert respuesta.status_code == 403
    assert respuesta.json()["detail"] == "Se requiere rol de cuadro"


def test_cuadro_no_puede_usar_endpoints_de_admin(cliente_admin, bd, hash_admin):
    cargo = crear_cargo(cliente_admin)
    cuadro = crear_cuadro(cliente_admin, cargo_id=cargo["id"], ci=CI_MASCULINO)
    bd.agregar(
        Usuario(
            username="cuadro.uno",
            hashed_password=hash_admin,
            rol="cuadro",
            cuadro_id=cuadro["id"],
            activo=True,
        )
    )
    token = create_access_token({"sub": "cuadro.uno"})
    respuesta = cliente_admin.get(
        "/api/v1/asp", headers={"Authorization": f"Bearer {token}"}
    )
    assert respuesta.status_code == 403
    assert respuesta.json()["detail"] == "Se requiere rol de administrador"


def test_me_de_cuadro_incluye_sus_datos(cliente_admin, bd, hash_admin):
    cargo = crear_cargo(cliente_admin)
    cuadro = crear_cuadro(cliente_admin, cargo_id=cargo["id"])
    bd.agregar(
        Usuario(
            username="cuadro.dos",
            hashed_password=hash_admin,
            rol="cuadro",
            cuadro_id=cuadro["id"],
            activo=True,
        )
    )
    token = create_access_token({"sub": "cuadro.dos"})
    respuesta = cliente_admin.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["rol"] == "cuadro"
    assert cuerpo["cuadro"]["nombre"] == "Luis"
    assert cuerpo["cuadro"]["area"] == "Seguridad"


def test_ultimo_acceso_se_actualiza_al_entrar(cliente, admin, bd):
    _login(cliente)
    from app.models.usuario import Usuario as ModeloUsuario

    def _leer(sesion):
        from sqlalchemy import select

        async def _run(s):
            return (
                await s.execute(select(ModeloUsuario).where(ModeloUsuario.id == admin.id))
            ).scalar_one()

        return _run(sesion)

    usuario = bd.ejecutar(_leer)
    assert usuario.ultimo_acceso is not None
    assert usuario.ultimo_acceso > datetime.now() - timedelta(minutes=5)


def test_logout_persiste_revocacion_en_bd(cliente, admin, bd):
    from app.core.security import decode_access_token
    from app.models.access_token_revocado import AccessTokenRevocado

    tokens = _login(cliente).json()
    jti = decode_access_token(tokens["access_token"])["jti"]

    respuesta = cliente.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert respuesta.status_code == 200

    def _contar(sesion):
        from sqlalchemy import select, func

        async def _run(s):
            result = await s.execute(
                select(func.count())
                .select_from(AccessTokenRevocado)
                .where(AccessTokenRevocado.jti == jti)
            )
            return result.scalar_one()

        return _run(sesion)

    assert bd.ejecutar(_contar) == 1


def test_token_revocado_rechazado_tras_logout(cliente, admin):
    tokens = _login(cliente).json()
    cabeceras = {"Authorization": f"Bearer {tokens['access_token']}"}

    salida = cliente.post(
        "/api/v1/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers=cabeceras,
    )
    assert salida.status_code == 200

    respuesta = cliente.get("/api/v1/auth/me", headers=cabeceras)
    assert respuesta.status_code == 401
    assert respuesta.json()["detail"] == "La sesión fue cerrada. Inicie sesión de nuevo"


def test_docs_ocultas_por_defecto(cliente):
    assert cliente.get("/docs").status_code == 404
    assert cliente.get("/redoc").status_code == 404
    assert cliente.get("/openapi.json").status_code == 404


def test_revocacion_no_depende_de_memoria(cliente, admin, bd):
    from app.core.security import decode_access_token
    from app.models.access_token_revocado import AccessTokenRevocado

    tokens = _login(cliente).json()
    payload = decode_access_token(tokens["access_token"])
    expires_at = datetime.fromtimestamp(payload["exp"])
    bd.agregar(
        AccessTokenRevocado(
            jti=payload["jti"],
            expires_at=expires_at,
        )
    )

    respuesta = cliente.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert respuesta.status_code == 401
    assert respuesta.json()["detail"] == "La sesión fue cerrada. Inicie sesión de nuevo"


def test_limpieza_borra_solo_expiradas(bd):
    from app.models.access_token_revocado import AccessTokenRevocado
    from app.services.token_service import limpiar_access_tokens_expirados

    ahora = datetime.now(UTC).replace(tzinfo=None)
    bd.agregar(
        AccessTokenRevocado(jti="expirado-jti", expires_at=ahora - timedelta(hours=1)),
        AccessTokenRevocado(jti="vigente-jti", expires_at=ahora + timedelta(hours=1)),
    )

    def _limpiar(sesion):
        async def _run(s):
            eliminados = await limpiar_access_tokens_expirados(s)
            await s.commit()
            return eliminados

        return _run(sesion)

    eliminados = bd.ejecutar(_limpiar)
    assert eliminados == 1

    def _contar_vigente(sesion):
        from sqlalchemy import func, select

        async def _run(s):
            result = await s.execute(
                select(func.count())
                .select_from(AccessTokenRevocado)
                .where(AccessTokenRevocado.jti == "vigente-jti")
            )
            return result.scalar_one()

        return _run(sesion)

    assert bd.ejecutar(_contar_vigente) == 1
