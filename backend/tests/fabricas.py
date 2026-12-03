"""Fábricas de datos para las pruebas de API.

Crean los registros a través de los propios endpoints (salvo los que no tienen
endpoint público, como las franjas) y devuelven el JSON de respuesta, de forma
que las pruebas se lean como una historia y no como un muro de diccionarios.
"""

from datetime import date, timedelta

from app.models.cuadro import FranjaCuadro

# CI válidos: los seis primeros dígitos son la fecha de nacimiento (AAMMDD) y el
# séptimo marca el sexo (impar para femenino, par para masculino).
CI_FEMENINO = "90010132345"  # 1990-01-01, femenino
CI_FEMENINO_2 = "85020232345"  # 1985-02-02, femenino
CI_MASCULINO = "88031522345"  # 1988-03-15, masculino


def crear_cargo(cliente, nombre="Enfermero", ambito="ambos", descripcion=None):
    respuesta = cliente.post(
        "/api/v1/cargos",
        json={"nombre": nombre, "ambito": ambito, "descripcion": descripcion},
    )
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def turno(nombre="Diurno", inicio="08:00:00", fin="20:00:00", requeridos=1):
    return {
        "nombre": nombre,
        "hora_inicio": inicio,
        "hora_fin": fin,
        "asp_requeridos": requeridos,
    }


def crear_posta(cliente, nombre="Posta Central", tipo="interior", turnos=None):
    respuesta = cliente.post(
        "/api/v1/postas",
        json={
            "nombre": nombre,
            "tipo": tipo,
            "descripcion": "Posta de prueba",
            "ubicacion": "Edificio A",
            "turnos": turnos if turnos is not None else [turno()],
        },
    )
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def crear_asp(
    cliente,
    ci=CI_FEMENINO,
    nombre="Ana",
    apellidos="Pérez",
    fecha_nacimiento="1990-01-01",
    sexo="femenino",
    cargo_id=None,
    fecha_ingreso="2015-03-01",
    **extras,
):
    cuerpo = {
        "ci": ci,
        "nombre": nombre,
        "apellidos": apellidos,
        "fecha_nacimiento": fecha_nacimiento,
        "sexo": sexo,
        "nivel_escolaridad": "universitario",
        "telefono": "55512345",
        "direccion": "Calle 1 #23",
        "fecha_ingreso": fecha_ingreso,
        "cargo_id": cargo_id,
    }
    cuerpo.update(extras)
    respuesta = cliente.post("/api/v1/asp", json=cuerpo)
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def crear_cuadro(
    cliente,
    nombre="Luis",
    apellidos="Gómez",
    ci=CI_MASCULINO,
    sexo="masculino",
    cargo_id=None,
    area="Seguridad",
    sin_guardia_vie_dom=False,
):
    respuesta = cliente.post(
        "/api/v1/cuadros",
        json={
            "nombre": nombre,
            "apellidos": apellidos,
            "ci": ci,
            "sexo": sexo,
            "cargo_id": cargo_id,
            "area": area,
            "sin_guardia_vie_dom": sin_guardia_vie_dom,
        },
    )
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def crear_franja(
    bd,
    nombre="Día",
    hora_inicio="08:00",
    hora_fin="20:00",
    dias_semana=None,
    sexo_permitido="masculino",
):
    return bd.agregar(
        FranjaCuadro(
            nombre=nombre,
            hora_inicio=hora_inicio,
            hora_fin=hora_fin,
            dias_semana=dias_semana if dias_semana is not None else list(range(7)),
            sexo_permitido=sexo_permitido,
            activa=True,
        )
    )


def crear_plan(cliente, anio=2026, mes=6, observaciones=None):
    respuesta = cliente.post(
        "/api/v1/planes-guardia-cuadro",
        json={"anio": anio, "mes": mes, "observaciones": observaciones},
    )
    assert respuesta.status_code == 201, respuesta.text
    return respuesta.json()


def fecha_futura(dias=7):
    return (date.today() + timedelta(days=dias)).isoformat()
