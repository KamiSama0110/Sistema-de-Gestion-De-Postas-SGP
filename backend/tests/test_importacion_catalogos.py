"""Pruebas de la importación de cargos, postas y turnos."""

import asyncio
from datetime import time
from io import BytesIO

import pytest
from fastapi import HTTPException
from openpyxl import load_workbook

from app.models.cargo import Cargo
from app.models.enums import AmbitoCargoEnum, TipoPostaEnum
from app.models.posta import Posta, TurnoPosta
from app.schemas.importacion import TipoImportacion
from app.services import importacion_service as servicio
from app.services.importacion.campos import CAMPOS_CARGO, CAMPOS_POSTA, CAMPOS_TURNO
from app.services.importacion.normalizacion import clave
from app.services.importacion.plantillas import ejemplo, generar_plantilla
from utilidades import construir_excel


class Catalogos:
    """Catálogo simulado: cargos, postas y turnos ya guardados."""

    def __init__(self):
        self.cargos = {}
        self.postas = {}
        self.turnos = set()

    def cargo(self, nombre, ambito=AmbitoCargoEnum.ambos.value):
        self.cargos[clave(nombre)] = (nombre, ambito)
        return self

    def posta(self, nombre, posta_id=1, activa=True):
        self.postas[clave(nombre)] = (posta_id, nombre, activa)
        return self

    def turno(self, posta_id, nombre, inicio, fin):
        self.turnos.add((posta_id, clave(nombre), inicio, fin))
        return self


@pytest.fixture
def catalogos(monkeypatch):
    datos = Catalogos()

    async def cargos(db):
        return datos.cargos

    async def postas(db):
        return datos.postas

    async def turnos(db):
        return datos.turnos

    monkeypatch.setattr(servicio, "_cargos_existentes", cargos)
    monkeypatch.setattr(servicio, "_postas_por_nombre", postas)
    monkeypatch.setattr(servicio, "_turnos_por_posta", turnos)
    return datos


def validar(db, tipo, filas, nombre="datos.xlsx"):
    return asyncio.run(
        servicio.previsualizar(db, tipo, construir_excel(tipo, filas), nombre)
    )


def confirmar(db, tipo, filas):
    return asyncio.run(servicio.confirmar(db, tipo, construir_excel(tipo, filas), "datos.xlsx"))


# --- Plantillas -----------------------------------------------------------


@pytest.mark.parametrize(
    "tipo,campos,hoja",
    [
        (TipoImportacion.cargos, CAMPOS_CARGO, "Cargos"),
        (TipoImportacion.postas, CAMPOS_POSTA, "Postas"),
        (TipoImportacion.turnos, CAMPOS_TURNO, "Turnos"),
    ],
)
def test_plantillas_nuevas_tienen_columnas_y_hojas(tipo, campos, hoja):
    libro = load_workbook(BytesIO(generar_plantilla(tipo)))
    assert libro.sheetnames[0] == hoja
    assert libro["Listas"].sheet_state == "hidden"
    assert [celda.value for celda in libro[hoja][1]] == [c.etiqueta for c in campos]
    assert libro[hoja].data_validations.dataValidation


def test_plantilla_de_turnos_lista_las_postas_activas():
    libro = load_workbook(BytesIO(generar_plantilla(TipoImportacion.turnos, postas=["Posta Central"])))
    assert libro["Listas"]["A2"].value == "Posta Central"


@pytest.mark.parametrize(
    "tipo",
    [TipoImportacion.cargos, TipoImportacion.postas],
)
def test_la_fila_de_ejemplo_es_valida(db, catalogos, tipo):
    resultado = validar(db, tipo, [ejemplo(tipo)])
    assert resultado.nuevas == 1, resultado.filas[0].motivos


def test_ejemplo_de_turno_es_valido(db, catalogos):
    catalogos.posta("Posta Central")
    resultado = validar(db, TipoImportacion.turnos, [ejemplo(TipoImportacion.turnos)])
    assert resultado.nuevas == 1, resultado.filas[0].motivos


# --- Cargos ---------------------------------------------------------------


def fila_cargo(**cambios):
    fila = {"nombre": "Jefe de turno", "ambito": "Ambos", "activo": "Sí"}
    fila.update(cambios)
    return fila


def test_cargo_valido_se_crea(db, catalogos):
    resumen = confirmar(db, TipoImportacion.cargos, [fila_cargo(descripcion="Manda el turno")])

    assert resumen.creados == 1
    cargo = db.objetos[0]
    assert isinstance(cargo, Cargo)
    assert cargo.nombre == "Jefe de turno"
    assert cargo.ambito == AmbitoCargoEnum.ambos
    assert cargo.activo is True


def test_cargo_sin_ambito_ni_activo_toma_los_valores_por_defecto(db, catalogos):
    resumen = confirmar(db, TipoImportacion.cargos, [{"nombre": "Operador"}])

    assert resumen.creados == 1
    assert db.objetos[0].ambito == AmbitoCargoEnum.ambos
    assert db.objetos[0].activo is True


def test_cargo_existente_es_error_y_sugiere_cambiar_el_ambito(db, catalogos):
    catalogos.cargo("Jefe de turno", AmbitoCargoEnum.asp.value)
    resultado = validar(db, TipoImportacion.cargos, [fila_cargo()])

    motivos = resultado.filas[0].motivos
    assert resultado.nuevas == 0
    assert any("Ya existe el cargo" in m and "Ámbito" not in m for m in motivos)
    assert any("cámbiele el ámbito" in m for m in motivos)
    assert any("ASP" in m for m in motivos)


def test_cargo_repetido_en_el_archivo_invalida_todas_las_filas(db, catalogos):
    resultado = validar(
        db,
        TipoImportacion.cargos,
        [fila_cargo(), fila_cargo(nombre="  jefe de TURNO ")],
    )

    assert resultado.nuevas == 0
    assert all("repetido en el archivo" in m for f in resultado.filas for m in f.motivos)


def test_ambito_desconocido_es_error(db, catalogos):
    resultado = validar(db, TipoImportacion.cargos, [fila_cargo(ambito="Guardia")])

    assert resultado.nuevas == 0
    assert "El ámbito debe ser ASP, Cuadro o Ambos." in resultado.filas[0].motivos


def test_cargo_inactivo_se_importa_desactivado(db, catalogos):
    resumen = confirmar(db, TipoImportacion.cargos, [fila_cargo(activo="No")])

    assert resumen.creados == 1
    assert db.objetos[0].activo is False


# --- Postas ---------------------------------------------------------------


def fila_posta(**cambios):
    fila = {"nombre": "Posta Central", "tipo": "Interior", "activa": "Sí"}
    fila.update(cambios)
    return fila


def test_posta_valida_se_crea(db, catalogos):
    resumen = confirmar(
        db,
        TipoImportacion.postas,
        [fila_posta(ubicacion="Edificio A", descripcion="Entrada principal")],
    )

    assert resumen.creados == 1
    posta = db.objetos[0]
    assert isinstance(posta, Posta)
    assert posta.tipo == TipoPostaEnum.interior
    assert posta.activa is True


def test_tipo_de_posta_se_normaliza_sin_acentos(db, catalogos):
    resumen = confirmar(db, TipoImportacion.postas, [fila_posta(tipo="punto critico")])

    assert resumen.creados == 1
    assert db.objetos[0].tipo == TipoPostaEnum.punto_critico


def test_tipo_de_posta_desconocido_es_error(db, catalogos):
    resultado = validar(db, TipoImportacion.postas, [fila_posta(tipo="Subterránea")])

    assert resultado.nuevas == 0
    assert "El tipo de posta debe ser Interior" in resultado.filas[0].motivos[0]


def test_posta_existente_es_error_y_no_se_actualiza(db, catalogos):
    catalogos.posta("Posta Central")
    resultado = validar(db, TipoImportacion.postas, [fila_posta(ubicacion="Otra")])

    assert resultado.nuevas == 0
    assert "Ya existe una posta con el nombre «Posta Central»" in resultado.filas[0].motivos[0]


def test_posta_repetida_en_el_archivo_invalida_todas_las_filas(db, catalogos):
    resultado = validar(
        db,
        TipoImportacion.postas,
        [fila_posta(), fila_posta(tipo="Perimetral")],
    )

    assert resultado.nuevas == 0
    assert all("está repetida en el archivo" in m for f in resultado.filas for m in f.motivos)


def test_posta_inactiva_se_importa_desactivada(db, catalogos):
    resumen = confirmar(db, TipoImportacion.postas, [fila_posta(activa="No")])

    assert resumen.creados == 1
    assert db.objetos[0].activa is False


# --- Turnos ---------------------------------------------------------------


def fila_turno(**cambios):
    fila = {
        "posta": "Posta Central",
        "nombre": "Diurno",
        "hora_inicio": "08:00",
        "hora_fin": "20:00",
        "asp_requeridos": 2,
        "activo": "Sí",
    }
    fila.update(cambios)
    return fila


def test_turno_valido_se_crea(db, catalogos):
    catalogos.posta("Posta Central")
    resumen = confirmar(db, TipoImportacion.turnos, [fila_turno()])

    assert resumen.creados == 1
    turno = db.objetos[0]
    assert isinstance(turno, TurnoPosta)
    assert turno.posta_id == 1
    assert turno.hora_inicio == time(8, 0)
    assert turno.asp_requeridos == 2
    assert turno.cruza_medianoche is False


def test_turno_nocturno_cruza_medianoche(db, catalogos):
    catalogos.posta("Posta Central")
    resumen = confirmar(
        db,
        TipoImportacion.turnos,
        [fila_turno(nombre="Nocturno", hora_inicio="20:00", hora_fin="08:00")],
    )

    assert resumen.creados == 1
    assert db.objetos[0].cruza_medianoche is True


def test_turno_sin_asp_requeridos_asume_uno(db, catalogos):
    catalogos.posta("Posta Central")
    resumen = confirmar(db, TipoImportacion.turnos, [fila_turno(asp_requeridos=None)])

    assert resumen.creados == 1
    assert db.objetos[0].asp_requeridos == 1


def test_turno_con_posta_inexistente_es_error(db, catalogos):
    resultado = validar(db, TipoImportacion.turnos, [fila_turno(posta="Posta Fantasma")])

    assert resultado.nuevas == 0
    assert "no existe" in resultado.filas[0].motivos[0]


def test_turno_en_posta_inactiva_es_error(db, catalogos):
    catalogos.posta("Posta Central", activa=False)
    resultado = validar(db, TipoImportacion.turnos, [fila_turno()])

    assert resultado.nuevas == 0
    assert "está inactiva" in resultado.filas[0].motivos[0]


def test_turno_con_horas_iguales_es_error(db, catalogos):
    catalogos.posta("Posta Central")
    resultado = validar(
        db,
        TipoImportacion.turnos,
        [fila_turno(hora_inicio="08:00", hora_fin="08:00")],
    )

    assert resultado.nuevas == 0
    assert any("no pueden ser iguales" in m for m in resultado.filas[0].motivos)


def test_hora_invalida_se_reporta(db, catalogos):
    catalogos.posta("Posta Central")
    resultado = validar(db, TipoImportacion.turnos, [fila_turno(hora_inicio="25:99")])

    assert resultado.nuevas == 0
    assert "no es una hora válida" in resultado.filas[0].motivos[0]


def test_hora_como_fraccion_de_dia(db, catalogos):
    catalogos.posta("Posta Central")
    resumen = confirmar(
        db,
        TipoImportacion.turnos,
        [fila_turno(hora_inicio=0.5, hora_fin=0.75, asp_requeridos=1)],
    )

    assert resumen.creados == 1
    assert db.objetos[0].hora_inicio == time(12, 0)
    assert db.objetos[0].hora_fin == time(18, 0)


def test_turno_ya_registrado_es_error(db, catalogos):
    catalogos.posta("Posta Central")
    catalogos.turno(1, "Diurno", "08:00", "20:00")
    resultado = validar(db, TipoImportacion.turnos, [fila_turno()])

    assert resultado.nuevas == 0
    assert "Ya existe un turno «Diurno»" in resultado.filas[0].motivos[0]


def test_mismo_nombre_con_otro_horario_genera_aviso(db, catalogos):
    catalogos.posta("Posta Central")
    catalogos.turno(1, "Diurno", "07:00", "19:00")
    resultado = validar(db, TipoImportacion.turnos, [fila_turno()])

    assert resultado.nuevas == 1
    assert any("ya tiene un turno llamado" in a for a in resultado.filas[0].avisos)


def test_turno_repetido_en_el_archivo_invalida_todas_las_filas(db, catalogos):
    catalogos.posta("Posta Central")
    resultado = validar(
        db,
        TipoImportacion.turnos,
        [fila_turno(), fila_turno(asp_requeridos=3)],
    )

    assert resultado.nuevas == 0
    assert all("está repetido en el archivo" in m for f in resultado.filas for m in f.motivos)


def test_turnos_con_el_mismo_nombre_y_horarios_distintos_avisan(db, catalogos):
    catalogos.posta("Posta Central")
    resultado = validar(
        db,
        TipoImportacion.turnos,
        [fila_turno(), fila_turno(hora_inicio="09:00", hora_fin="21:00")],
    )

    assert resultado.nuevas == 2
    assert all(
        any("mismo nombre" in a for a in f.avisos) for f in resultado.filas
    )


def test_vista_previa_muestra_el_detalle_del_tipo(db, catalogos):
    catalogos.posta("Posta Central")
    resultado = validar(db, TipoImportacion.turnos, [fila_turno()])

    detalle = resultado.filas[0].detalle
    assert detalle["Posta"] == "Posta Central"
    assert detalle["Turno"] == "Diurno"
    assert detalle["Horario"] == "08:00-20:00"


def test_confirmar_sin_filas_validas_no_escribe(db, catalogos):
    with pytest.raises(HTTPException) as error:
        confirmar(db, TipoImportacion.postas, [fila_posta(tipo="Nada")])
    assert error.value.status_code == 400
    assert db.objetos == []
    assert db.commits == 0
