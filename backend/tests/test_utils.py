"""Pruebas unitarias de las utilidades compartidas.

No tocan base de datos ni la API: son funciones puras donde un cambio de regla
(por ejemplo, el margen de cierre) rompe cosas en silencio, así que conviene
tenerlas fijadas.
"""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from app.models.enums import SexoEnum
from app.utils.cierre import (
    MARGEN_CIERRE,
    condicion_asp_sin_cerrar,
    condicion_cuadro_sin_cerrar,
    limite_cierre,
    vencida,
)
from app.utils.validators import (
    add_years,
    normalizar_telefono,
    texto_no_vacio,
    texto_opcional_no_vacio,
    validar_ci_cubano,
    validar_ci_formato,
    validar_ci_paridad,
    validar_fecha_no_futura,
    validar_password,
)

from fabricas import CI_FEMENINO, CI_MASCULINO


# ---------------------------------------------------------------------------
# Textos
# ---------------------------------------------------------------------------


def test_texto_no_vacio_limpia_espacios():
    assert texto_no_vacio("  Hola  ", "Nombre") == "Hola"


@pytest.mark.parametrize("valor", ["", "   ", None, 123, []])
def test_texto_no_vacio_rechaza_vacios(valor):
    with pytest.raises(ValueError):
        texto_no_vacio(valor, "Nombre")


def test_texto_no_vacio_incluye_el_campo_en_el_mensaje():
    with pytest.raises(ValueError, match="Descripción"):
        texto_no_vacio("", "Descripción")


def test_texto_opcional_admite_none():
    assert texto_opcional_no_vacio(None, "Campo") is None
    assert texto_opcional_no_vacio("  algo ", "Campo") == "algo"
    with pytest.raises(ValueError):
        texto_opcional_no_vacio("   ", "Campo")


# ---------------------------------------------------------------------------
# Teléfonos
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("55512345", "+5355512345"),
        ("5551-2345", "+5355512345"),
        ("5551 2345", "+5355512345"),
        ("+5355512345", "+5355512345"),
        (" 55512345 ", "+5355512345"),
    ],
)
def test_normalizar_telefono_acepta_formatos_cubanos(entrada, esperado):
    assert normalizar_telefono(entrada) == esperado


@pytest.mark.parametrize("entrada", ["", "   ", None])
def test_normalizar_telefono_vacio_es_none(entrada):
    assert normalizar_telefono(entrada) is None


@pytest.mark.parametrize(
    "entrada",
    ["1234567", "123456789", "+3455512345", "5551abc5", "abc", 55512345],
)
def test_normalizar_telefono_rechaza_invalidos(entrada):
    with pytest.raises(ValueError):
        normalizar_telefono(entrada)


# ---------------------------------------------------------------------------
# Carnet de identidad
# ---------------------------------------------------------------------------


def test_validar_ci_formato_acepta_once_digitos():
    assert validar_ci_formato(CI_FEMENINO) == CI_FEMENINO


@pytest.mark.parametrize("ci", ["1234567890", "123456789012", "1234567890a", ""])
def test_validar_ci_formato_rechaza_invalidos(ci):
    with pytest.raises(ValueError):
        validar_ci_formato(ci)


def test_validar_ci_paridad_coincide_con_el_sexo():
    assert validar_ci_paridad(CI_MASCULINO, SexoEnum.masculino) == CI_MASCULINO
    assert validar_ci_paridad(CI_FEMENINO, SexoEnum.femenino) == CI_FEMENINO


def test_validar_ci_paridad_rechaza_sexo_contrario():
    with pytest.raises(ValueError, match="par para masculino"):
        validar_ci_paridad(CI_FEMENINO, SexoEnum.masculino)
    with pytest.raises(ValueError, match="impar para femenino"):
        validar_ci_paridad(CI_MASCULINO, SexoEnum.femenino)


def test_validar_ci_cubano_completo():
    assert (
        validar_ci_cubano(CI_FEMENINO, date(1990, 1, 1), SexoEnum.femenino)
        == CI_FEMENINO
    )


def test_validar_ci_cubano_rechaza_fecha_que_no_coincide():
    with pytest.raises(ValueError, match="fecha de nacimiento"):
        validar_ci_cubano(CI_FEMENINO, date(1991, 1, 1), SexoEnum.femenino)


# ---------------------------------------------------------------------------
# Fechas y contraseñas
# ---------------------------------------------------------------------------


def test_add_years_normal():
    assert add_years(date(2000, 5, 20), 3) == date(2003, 5, 20)


def test_add_years_ajusta_29_de_febrero():
    assert add_years(date(2024, 2, 29), 1) == date(2025, 2, 28)
    assert add_years(date(2024, 2, 29), 4) == date(2028, 2, 29)


def test_validar_fecha_no_futura():
    assert validar_fecha_no_futura(date.today(), "Fecha") == date.today()
    with pytest.raises(ValueError, match="no puede ser futura"):
        validar_fecha_no_futura(date.today() + timedelta(days=1), "Fecha")


def test_validar_password():
    assert validar_password("ClaveSegura123") == "ClaveSegura123"
    with pytest.raises(ValueError, match="8 caracteres"):
        validar_password("1234567")


def test_validar_password_rechaza_demo():
    with pytest.raises(ValueError):
        validar_password("admin1234")
    with pytest.raises(ValueError):
        validar_password("Password")


# ---------------------------------------------------------------------------
# Paginación
# ---------------------------------------------------------------------------


def test_paginar_aplica_offset_y_limit():
    from sqlalchemy import select
    from app.models.cargo import Cargo
    from app.utils.pagination import paginar

    query = paginar(select(Cargo), page=3, size=10)
    sql = str(query.compile(compile_kwargs={"literal_binds": True}))
    assert "LIMIT 10" in sql
    assert "OFFSET 20" in sql


# ---------------------------------------------------------------------------
# Regla de cierre de guardias
# ---------------------------------------------------------------------------


AHORA = datetime(2026, 6, 15, 12, 0, 0)


def test_limite_cierre_usa_el_margen_configurado():
    assert limite_cierre(AHORA) == AHORA - MARGEN_CIERRE
    assert MARGEN_CIERRE == timedelta(hours=24)


def test_vencida_justo_en_el_limite_no_esta_vencida():
    limite = limite_cierre(AHORA)
    assert vencida(limite, AHORA) is False
    assert vencida(limite - timedelta(seconds=1), AHORA) is True


def test_condicion_asp_sin_cerrar_compila():
    consulta = select(1).where(condicion_asp_sin_cerrar(AHORA))
    sql = str(consulta.compile(dialect=postgresql.dialect()))
    assert "guardia.estado" in sql
    assert "turno_posta.cruza_medianoche" in sql


def test_condicion_cuadro_sin_cerrar_compila():
    consulta = select(1).where(condicion_cuadro_sin_cerrar(AHORA))
    sql = str(consulta.compile(dialect=postgresql.dialect()))
    assert "plan_guardia_cuadro.estado" in sql
    assert "franja_cuadro.hora_fin" in sql


def test_condiciones_de_cierre_respetan_el_margen():
    """El límite depende del reloj, aunque el SQL generado sea el mismo."""
    def parametros(ahora):
        return select(1).where(condicion_asp_sin_cerrar(ahora)).compile().params

    temprano = parametros(AHORA)
    tarde = parametros(AHORA + timedelta(days=2))
    assert temprano != tarde
    # `fecha_4` es el día anterior al límite de cierre (para turnos que cruzan
    # la medianoche): límite 14/06 12:00 -> día previo 13/06.
    assert temprano["fecha_4"] == AHORA.date() - timedelta(days=2)
    assert tarde["fecha_4"] == (AHORA + timedelta(days=2)).date() - timedelta(days=2)
