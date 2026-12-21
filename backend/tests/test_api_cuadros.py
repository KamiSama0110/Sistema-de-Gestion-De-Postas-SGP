"""Pruebas del catálogo de cuadros y de sus cuentas de acceso."""

from fabricas import CI_FEMENINO, CI_FEMENINO_2, CI_MASCULINO, crear_cargo, crear_cuadro


def _cuerpo_cuadro(**cambios):
    cuerpo = {
        "nombre": "Luis",
        "apellidos": "Gómez",
        "ci": CI_MASCULINO,
        "sexo": "masculino",
        "area": "Seguridad",
    }
    cuerpo.update(cambios)
    return cuerpo


def test_crear_cuadro_con_cargo_del_catalogo(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Oficial", ambito="cuadro")
    cuadro = crear_cuadro(cliente_admin, cargo_id=cargo["id"])
    assert cuadro["cargo_id"] == cargo["id"]
    assert cuadro["cargo"] == "Oficial"
    assert cuadro["activo"] is True


def test_crear_cuadro_con_cargo_legacy_por_texto(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Oficial", ambito="ambos")
    respuesta = cliente_admin.post(
        "/api/v1/cuadros",
        json={
            "nombre": "Luis",
            "apellidos": "Gómez",
            "ci": CI_MASCULINO,
            "sexo": "masculino",
            "area": "Seguridad",
            "cargo": "oficial",
        },
    )
    assert respuesta.status_code == 201
    cuerpo = respuesta.json()
    assert cuerpo["cargo_id"] == cargo["id"]
    assert cuerpo["cargo"] == "Oficial"


def test_cuadro_sin_cargo_es_rechazado(cliente_admin):
    respuesta = cliente_admin.post("/api/v1/cuadros", json=_cuerpo_cuadro())
    assert respuesta.status_code == 422


def test_cargo_de_ambito_asp_no_sirve_para_un_cuadro(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Solo ASP", ambito="asp")
    respuesta = cliente_admin.post(
        "/api/v1/cuadros", json=_cuerpo_cuadro(cargo_id=cargo["id"])
    )
    assert respuesta.status_code == 400
    assert "no existe o está inactivo" in respuesta.json()["detail"]


def test_ci_duplicado(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Oficial", ambito="cuadro")
    crear_cuadro(cliente_admin, cargo_id=cargo["id"])

    respuesta = cliente_admin.post(
        "/api/v1/cuadros", json=_cuerpo_cuadro(cargo_id=cargo["id"])
    )
    assert respuesta.status_code == 409
    assert respuesta.json()["detail"] == "El CI ya está registrado"


def test_ci_con_paridad_incorrecta(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Oficial", ambito="cuadro")
    respuesta = cliente_admin.post(
        "/api/v1/cuadros",
        json=_cuerpo_cuadro(cargo_id=cargo["id"], sexo="femenino"),
    )
    assert respuesta.status_code == 422
    assert "séptimo dígito" in respuesta.text


def test_listar_cuadros_con_filtros(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Oficial", ambito="cuadro")
    masculino = crear_cuadro(cliente_admin, cargo_id=cargo["id"])
    femenino = crear_cuadro(
        cliente_admin,
        cargo_id=cargo["id"],
        nombre="Marta",
        apellidos="Ruiz",
        ci=CI_FEMENINO_2,
        sexo="femenino",
        sin_guardia_vie_dom=True,
    )

    todos = cliente_admin.get("/api/v1/cuadros").json()
    assert todos["total"] == 2

    por_sexo = cliente_admin.get("/api/v1/cuadros", params={"sexo": "femenino"}).json()
    assert [c["id"] for c in por_sexo["items"]] == [femenino["id"]]

    por_busqueda = cliente_admin.get("/api/v1/cuadros", params={"q": "marta"}).json()
    assert [c["id"] for c in por_busqueda["items"]] == [femenino["id"]]

    sin_finde = cliente_admin.get(
        "/api/v1/cuadros", params={"sin_guardia_vie_dom": True}
    ).json()
    assert [c["id"] for c in sin_finde["items"]] == [femenino["id"]]

    cliente_admin.patch(
        f"/api/v1/cuadros/{masculino['id']}/estado", json={"activo": False}
    )
    activos = cliente_admin.get("/api/v1/cuadros", params={"activo": True}).json()
    assert [c["id"] for c in activos["items"]] == [femenino["id"]]


def test_desactivar_cuadro_desactiva_su_cuenta(cliente_admin, bd):
    from app.core.security import create_access_token

    cargo = crear_cargo(cliente_admin, nombre="Oficial", ambito="cuadro")
    cuadro = crear_cuadro(cliente_admin, cargo_id=cargo["id"])

    creacion = cliente_admin.post(
        f"/api/v1/cuadros/{cuadro['id']}/cuenta",
        json={"username": "lgomez", "password": "ClaveSegura1"},
    )
    assert creacion.status_code == 201
    assert creacion.json()["existe"] is True

    token = create_access_token({"sub": "lgomez"})
    assert (
        cliente_admin.get(
            "/api/v1/mis-guardias", headers={"Authorization": f"Bearer {token}"}
        ).status_code
        == 200
    )

    respuesta = cliente_admin.patch(
        f"/api/v1/cuadros/{cuadro['id']}/estado", json={"activo": False}
    )
    assert respuesta.status_code == 200

    # La cuenta queda inactiva junto con el cuadro.
    despues = cliente_admin.get(
        "/api/v1/mis-guardias", headers={"Authorization": f"Bearer {token}"}
    )
    assert despues.status_code == 401

    cuenta = cliente_admin.get(f"/api/v1/cuadros/{cuadro['id']}/cuenta").json()
    assert cuenta["activo"] is False


def test_cuenta_de_acceso_completa(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Oficial", ambito="cuadro")
    cuadro = crear_cuadro(cliente_admin, cargo_id=cargo["id"])

    vacia = cliente_admin.get(f"/api/v1/cuadros/{cuadro['id']}/cuenta").json()
    assert vacia["existe"] is False
    assert vacia["username"] is None

    creada = cliente_admin.post(
        f"/api/v1/cuadros/{cuadro['id']}/cuenta",
        json={"username": "lgomez", "password": "ClaveSegura1"},
    )
    assert creada.status_code == 201
    assert creada.json()["username"] == "lgomez"

    # No puede haber dos cuentas para el mismo cuadro.
    repetida = cliente_admin.post(
        f"/api/v1/cuadros/{cuadro['id']}/cuenta",
        json={"username": "otro", "password": "ClaveSegura1"},
    )
    assert repetida.status_code == 409
    assert repetida.json()["detail"] == "El cuadro ya tiene una cuenta de acceso"


def test_usuario_de_cuenta_duplicado(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Oficial", ambito="cuadro")
    primero = crear_cuadro(cliente_admin, cargo_id=cargo["id"])
    segundo = crear_cuadro(
        cliente_admin,
        cargo_id=cargo["id"],
        nombre="Marta",
        apellidos="Ruiz",
        ci=CI_FEMENINO,
        sexo="femenino",
    )
    cliente_admin.post(
        f"/api/v1/cuadros/{primero['id']}/cuenta",
        json={"username": "lgomez", "password": "ClaveSegura1"},
    )
    respuesta = cliente_admin.post(
        f"/api/v1/cuadros/{segundo['id']}/cuenta",
        json={"username": "lgomez", "password": "ClaveSegura1"},
    )
    assert respuesta.status_code == 409
    assert respuesta.json()["detail"] == "El nombre de usuario ya existe"


def test_cambiar_password_de_la_cuenta(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Oficial", ambito="cuadro")
    cuadro = crear_cuadro(cliente_admin, cargo_id=cargo["id"])
    cliente_admin.post(
        f"/api/v1/cuadros/{cuadro['id']}/cuenta",
        json={"username": "lgomez", "password": "ClaveSegura1"},
    )

    respuesta = cliente_admin.patch(
        f"/api/v1/cuadros/{cuadro['id']}/cuenta/password",
        json={"password_nueva": "OtraClave123"},
    )
    assert respuesta.status_code == 200

    vieja = cliente_admin.post(
        "/api/v1/auth/login", json={"username": "lgomez", "password": "ClaveSegura1"}
    )
    assert vieja.status_code == 401

    nueva = cliente_admin.post(
        "/api/v1/auth/login", json={"username": "lgomez", "password": "OtraClave123"}
    )
    assert nueva.status_code == 200


def test_cambiar_password_sin_cuenta(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Oficial", ambito="cuadro")
    cuadro = crear_cuadro(cliente_admin, cargo_id=cargo["id"])
    respuesta = cliente_admin.patch(
        f"/api/v1/cuadros/{cuadro['id']}/cuenta/password",
        json={"password_nueva": "OtraClave123"},
    )
    assert respuesta.status_code == 404


def test_cuenta_con_password_corta(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Oficial", ambito="cuadro")
    cuadro = crear_cuadro(cliente_admin, cargo_id=cargo["id"])
    respuesta = cliente_admin.post(
        f"/api/v1/cuadros/{cuadro['id']}/cuenta",
        json={"username": "lgomez", "password": "corta"},
    )
    assert respuesta.status_code == 422


def test_cuenta_rechaza_password_demo(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Oficial", ambito="cuadro")
    cuadro = crear_cuadro(cliente_admin, cargo_id=cargo["id"])
    respuesta = cliente_admin.post(
        f"/api/v1/cuadros/{cuadro['id']}/cuenta",
        json={"username": "lgomez", "password": "admin1234"},
    )
    assert respuesta.status_code == 422


def test_cambio_password_rechaza_password_demo(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Oficial", ambito="cuadro")
    cuadro = crear_cuadro(cliente_admin, cargo_id=cargo["id"])
    respuesta = cliente_admin.patch(
        f"/api/v1/cuadros/{cuadro['id']}/cuenta/password",
        json={"password_nueva": "Password"},
    )
    assert respuesta.status_code == 422


def test_obtener_cuadro_inexistente(cliente_admin):
    assert cliente_admin.get("/api/v1/cuadros/999").status_code == 404


def test_actualizar_cuadro(cliente_admin):
    cargo = crear_cargo(cliente_admin, nombre="Oficial", ambito="cuadro")
    cuadro = crear_cuadro(cliente_admin, cargo_id=cargo["id"])

    respuesta = cliente_admin.patch(
        f"/api/v1/cuadros/{cuadro['id']}", json={"area": "Vigilancia", "telefono": "55512345"}
    )
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["area"] == "Vigilancia"
    assert cuerpo["telefono"] == "+5355512345"
