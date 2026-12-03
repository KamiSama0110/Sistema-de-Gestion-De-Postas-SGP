"""Pruebas del motor de importación desde Excel."""

import asyncio
from io import BytesIO

import pytest
from fastapi import HTTPException
from openpyxl import load_workbook

from app.models.asp import ASP
from app.models.cuadro import Cuadro
from app.schemas.importacion import (
    FilaPreview,
    PreviewResponse,
    ResumenImportacion,
    TipoImportacion,
)
from app.services import importacion_service as servicio
from app.services.importacion.base import Cargos
from app.services.importacion.campos import CAMPOS_ASP, CAMPOS_CUADRO
from app.services.importacion.lector import a_ci
from app.services.importacion.plantillas import ejemplo, generar_errores, generar_plantilla
from utilidades import construir_excel


class Catalogo:
    """Datos de base de datos simulados para las pruebas."""

    def __init__(self):
        self.cargos = Cargos()
        self.ci = {}
        self.nombres = set()

    def cargo(self, nombre, cargo_id, propio=True):
        destino = self.cargos.compatibles if propio else self.cargos.otros
        from app.services.importacion.normalizacion import clave

        destino[clave(nombre)] = (cargo_id, nombre)
        return self


@pytest.fixture
def catalogo(monkeypatch):
    datos = Catalogo()

    async def cargos(db, tipo):
        return datos.cargos

    async def ci(db, tipo):
        return datos.ci

    async def nombres(db):
        return datos.nombres

    monkeypatch.setattr(servicio, "_cargos_por_ambito", cargos)
    monkeypatch.setattr(servicio, "_ci_existentes", ci)
    monkeypatch.setattr(servicio, "_nombres_existentes", nombres)
    return datos


def fila_asp(**cambios):
    fila = {
        "ci": "90010132345",
        "nombre": "Ana",
        "apellidos": "Pérez Gómez",
        "fecha_nacimiento": "01/01/1990",
        "sexo": "Femenino",
        "nivel_escolaridad": "Universitario",
        "cargo": "Oficial de guardia",
        "fecha_ingreso": "15/03/2015",
        "estado": "Activo",
    }
    fila.update(cambios)
    return fila


def fila_cuadro(**cambios):
    fila = {
        "ci": "85031588765",
        "nombre": "Luis",
        "apellidos": "Martínez Ruiz",
        "sexo": "Masculino",
        "cargo": "Operador de cuadro",
        "area": "Cuadro de mando",
    }
    fila.update(cambios)
    return fila


def validar(db, tipo, contenido, nombre="datos.xlsx") -> PreviewResponse:
    return asyncio.run(servicio.previsualizar(db, tipo, contenido, nombre))


def confirmar(db, tipo, contenido, nombre="datos.xlsx") -> ResumenImportacion:
    return asyncio.run(servicio.confirmar(db, tipo, contenido, nombre))


# --- Plantillas -----------------------------------------------------------


def test_plantilla_asp_tiene_hojas_y_columnas():
    libro = load_workbook(BytesIO(generar_plantilla(TipoImportacion.asp, ["Oficial de guardia"])))
    assert libro.sheetnames[0] == "ASP"
    assert {"Instrucciones", "Ejemplo", "Listas"} <= set(libro.sheetnames)
    assert libro["Listas"].sheet_state == "hidden"

    hoja = libro["ASP"]
    encabezados = [celda.value for celda in hoja[1]]
    assert encabezados == [campo.etiqueta for campo in CAMPOS_ASP]
    assert hoja.freeze_panes == "A2"
    assert hoja.data_validations.dataValidation


def test_plantilla_cuadros_no_pide_escolaridad_ni_fechas():
    libro = load_workbook(BytesIO(generar_plantilla(TipoImportacion.cuadros, ["Operador"])))
    encabezados = [celda.value for celda in libro["Cuadros"][1]]
    assert encabezados == [campo.etiqueta for campo in CAMPOS_CUADRO]
    assert "Escolaridad" not in encabezados
    assert "Activo" in encabezados


def test_plantilla_incluye_los_cargos_en_la_lista():
    libro = load_workbook(BytesIO(generar_plantilla(TipoImportacion.asp, ["Oficial de guardia"])))
    lista = [celda.value for celda in libro["Listas"]["A"]]
    assert "Oficial de guardia" in lista


@pytest.mark.parametrize("tipo,cargo", [
    (TipoImportacion.asp, "Oficial de guardia"),
    (TipoImportacion.cuadros, "Operador de cuadro"),
])
def test_la_fila_de_ejemplo_es_valida(db, catalogo, tipo, cargo):
    """La fila de ejemplo de la plantilla debe pasar todas las validaciones."""
    catalogo.cargo(cargo, 1)
    resultado = validar(db, tipo, construir_excel(tipo, [ejemplo(tipo)]))
    assert resultado.nuevas == 1, resultado.filas[0].motivos


# --- Validación de ASP ----------------------------------------------------


def test_asp_valida_importa(db, catalogo):
    catalogo.cargo("Oficial de guardia", 1)
    resultado = validar(db, TipoImportacion.asp, construir_excel(TipoImportacion.asp, [fila_asp()]))

    assert resultado.nuevas == 1
    assert resultado.con_error == 0
    assert resultado.filas[0].estado == "nueva"
    assert db.objetos == []


def test_cargo_inexistente_es_error_y_no_se_crea(db, catalogo):
    resultado = validar(
        db,
        TipoImportacion.asp,
        construir_excel(TipoImportacion.asp, [fila_asp(cargo="Cargo inventado")]),
    )

    motivos = resultado.filas[0].motivos
    assert resultado.nuevas == 0
    assert any("no existe en el catálogo" in motivo for motivo in motivos)
    assert "Cargo inventado" in resultado.filas[0].cargo


def test_cargo_de_otro_ambito_es_error(db, catalogo):
    catalogo.cargo("Operador de cuadro", 9, propio=False)
    resultado = validar(
        db,
        TipoImportacion.asp,
        construir_excel(TipoImportacion.asp, [fila_asp(cargo="Operador de cuadro")]),
    )
    assert any("no está habilitado" in m for m in resultado.filas[0].motivos)


def test_ci_existente_es_error(db, catalogo):
    catalogo.cargo("Oficial de guardia", 1)
    catalogo.ci["90010132345"] = "ASP de Ana Pérez Gómez"

    resultado = validar(db, TipoImportacion.asp, construir_excel(TipoImportacion.asp, [fila_asp()]))

    assert resultado.nuevas == 0
    assert resultado.archivo_ya_importado is True
    assert any("ya está registrado" in m for m in resultado.filas[0].motivos)


def test_ci_repetido_en_el_archivo_invalida_todas_las_filas(db, catalogo):
    catalogo.cargo("Oficial de guardia", 1)
    filas = [fila_asp(), fila_asp(nombre="Otra")]
    resultado = validar(db, TipoImportacion.asp, construir_excel(TipoImportacion.asp, filas))

    assert resultado.nuevas == 0
    assert all("repetido en el archivo" in " ".join(f.motivos) for f in resultado.filas)


def test_fecha_invalida_se_reporta(db, catalogo):
    catalogo.cargo("Oficial de guardia", 1)
    resultado = validar(
        db,
        TipoImportacion.asp,
        construir_excel(TipoImportacion.asp, [fila_asp(fecha_nacimiento="31/02/1990")]),
    )
    assert any("no es una fecha válida" in m for m in resultado.filas[0].motivos)


def test_ci_incoherente_con_fecha_y_sexo(db, catalogo):
    catalogo.cargo("Oficial de guardia", 1)
    resultado = validar(
        db,
        TipoImportacion.asp,
        construir_excel(TipoImportacion.asp, [fila_asp(sexo="Masculino")]),
    )
    assert any("par" in m for m in resultado.filas[0].motivos)


def test_estado_vacio_se_crea_activo(db, catalogo):
    catalogo.cargo("Oficial de guardia", 1)
    resultado = validar(
        db, TipoImportacion.asp, construir_excel(TipoImportacion.asp, [fila_asp(estado=None)])
    )
    assert resultado.nuevas == 1
    datos = resultado.filas[0]
    assert datos.estado == "nueva"


def test_estado_desconocido_es_error(db, catalogo):
    catalogo.cargo("Oficial de guardia", 1)
    resultado = validar(
        db, TipoImportacion.asp, construir_excel(TipoImportacion.asp, [fila_asp(estado="Jubilado")])
    )
    assert any("estado debe ser" in m for m in resultado.filas[0].motivos)


def test_avisos_por_nombre_repetido(db, catalogo):
    catalogo.cargo("Oficial de guardia", 1)
    catalogo.nombres.add("ana perez gomez")
    resultado = validar(db, TipoImportacion.asp, construir_excel(TipoImportacion.asp, [fila_asp()]))
    assert resultado.nuevas == 1
    assert any("mismo nombre" in aviso for aviso in resultado.filas[0].avisos)


# --- Validación de cuadros ------------------------------------------------


def test_cuadro_valido_y_cargo_legacy(db, catalogo):
    catalogo.cargo("Operador de cuadro", 5)
    resumen = confirmar(
        db, TipoImportacion.cuadros, construir_excel(TipoImportacion.cuadros, [fila_cuadro()])
    )

    assert resumen.creados == 1
    objeto = db.objetos[0]
    assert isinstance(objeto, Cuadro)
    assert objeto.cargo_id == 5
    assert objeto.cargo == "Operador de cuadro"
    assert objeto.activo is True
    assert db.commits == 1


def test_cuadro_con_activo_no_reconocido(db, catalogo):
    catalogo.cargo("Operador de cuadro", 5)
    resultado = validar(
        db,
        TipoImportacion.cuadros,
        construir_excel(TipoImportacion.cuadros, [fila_cuadro(activo="tal vez")]),
    )
    assert any("debe ser Sí o No" in m for m in resultado.filas[0].motivos)


def test_cuadro_ci_de_otro_cuadro(db, catalogo):
    catalogo.cargo("Operador de cuadro", 5)
    catalogo.ci["85031588765"] = "cuadro de Luis Martínez Ruiz"
    resultado = validar(
        db, TipoImportacion.cuadros, construir_excel(TipoImportacion.cuadros, [fila_cuadro()])
    )
    assert any("ya está registrado" in m for m in resultado.filas[0].motivos)


# --- Lectura del archivo --------------------------------------------------


def test_detecta_encabezado_con_titulo_encima(db, catalogo):
    catalogo.cargo("Oficial de guardia", 1)
    contenido = construir_excel(
        TipoImportacion.asp, [fila_asp()], titulo="Listado de personal"
    )
    resultado = validar(db, TipoImportacion.asp, contenido)
    assert resultado.nuevas == 1


def test_columna_obligatoria_faltante(db, catalogo):
    contenido = construir_excel(
        TipoImportacion.asp,
        [fila_asp()],
        encabezados=["CI", "Nombre"] + ["Relleno"] * (len(CAMPOS_ASP) - 2),
    )
    with pytest.raises(HTTPException) as error:
        validar(db, TipoImportacion.asp, contenido)
    assert error.value.status_code == 400
    assert "Faltan columnas obligatorias" in error.value.detail


def test_extension_no_permitida(db, catalogo):
    with pytest.raises(HTTPException) as error:
        validar(db, TipoImportacion.asp, b"contenido", nombre="datos.xls")
    assert error.value.status_code == 400
    assert ".xlsx" in error.value.detail


def test_archivo_corrupto(db, catalogo):
    with pytest.raises(HTTPException) as error:
        validar(db, TipoImportacion.asp, b"no soy un excel", nombre="datos.xlsx")
    assert error.value.status_code == 400


def test_archivo_sin_filas(db, catalogo):
    with pytest.raises(HTTPException) as error:
        validar(db, TipoImportacion.asp, construir_excel(TipoImportacion.asp, []))
    assert error.value.status_code == 400


def test_limite_de_filas(db, catalogo):
    filas = [fila_asp() for _ in range(2001)]
    with pytest.raises(HTTPException) as error:
        validar(db, TipoImportacion.asp, construir_excel(TipoImportacion.asp, filas))
    assert error.value.status_code == 400
    assert "más de 2000 filas" in error.value.detail


def test_ci_numerico_recupera_los_ceros():
    assert a_ci(1012345) == "00001012345"
    assert a_ci("01010112345") == "01010112345"
    with pytest.raises(ValueError):
        a_ci("abc")


def test_fila_vacia_no_cuenta(db, catalogo):
    catalogo.cargo("Oficial de guardia", 1)
    contenido = construir_excel(TipoImportacion.asp, [fila_asp(), {}])
    resultado = validar(db, TipoImportacion.asp, contenido)
    assert resultado.total_filas == 1


# --- Confirmación ---------------------------------------------------------


def test_confirmar_importa_solo_las_validas(db, catalogo):
    catalogo.cargo("Oficial de guardia", 1)
    filas = [fila_asp(), fila_asp(ci="90010132346", nombre="Otra", cargo="Inexistente")]
    resumen = confirmar(db, TipoImportacion.asp, construir_excel(TipoImportacion.asp, filas))

    assert resumen.creados == 1
    assert resumen.con_error == 1
    assert len(db.objetos) == 1
    assert isinstance(db.objetos[0], ASP)
    assert resumen.filas_error[0].valores["ci"] == "90010132346"


def test_confirmar_sin_filas_validas_no_escribe(db, catalogo):
    catalogo.cargo("Oficial de guardia", 1)
    contenido = construir_excel(TipoImportacion.asp, [fila_asp(cargo="Inexistente")])
    with pytest.raises(HTTPException) as error:
        confirmar(db, TipoImportacion.asp, contenido)
    assert error.value.status_code == 400
    assert db.objetos == []
    assert db.commits == 0


# --- Excel de errores -----------------------------------------------------


def test_excel_de_errores_conserva_columnas_y_escapa_formulas():
    filas = [
        FilaPreview(
            fila=3,
            ci="90010132345",
            estado="error",
            motivos=["El cargo «X» no existe en el catálogo."],
            valores={"ci": "90010132345", "nombre": "=HYPERLINK(\"http://mal\")", "cargo": "X"},
        )
    ]
    libro = load_workbook(BytesIO(generar_errores(TipoImportacion.asp, filas)))
    hoja = libro["Errores"]

    assert hoja["A1"].value == "Fila"
    assert hoja["B1"].value == "Motivo"
    assert hoja["C1"].value == "CI"
    assert hoja["A2"].value == 3
    assert "no existe" in hoja["B2"].value
    # El texto con "=" se guarda como texto, no como fórmula.
    assert hoja["D2"].data_type == "s"
    assert hoja["D2"].value.startswith("=HYPERLINK")


def test_endpoint_de_errores_rechaza_lista_vacia():
    with pytest.raises(HTTPException) as error:
        asyncio.run(servicio.errores(TipoImportacion.asp, []))
    assert error.value.status_code == 400
