"""Utilidades compartidas por las pruebas de importación."""

from datetime import date, datetime
from io import BytesIO

from openpyxl import Workbook

from app.schemas.importacion import TipoImportacion
from app.services.importacion.campos import campos_de


class FakeSession:
    """Sesión mínima: guarda los objetos y cuenta confirmaciones."""

    def __init__(self):
        self.objetos = []
        self.commits = 0
        self.rollbacks = 0

    def add_all(self, objetos):
        self.objetos.extend(objetos)

    def add(self, objeto):
        self.objetos.append(objeto)

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1


def construir_excel(tipo, filas, encabezados=None, hoja=None, titulo=None):
    """Arma un .xlsx en memoria con las columnas de la plantilla."""
    campos = campos_de(tipo)
    libro = Workbook()
    activa = libro.active
    activa.title = hoja or ("ASP" if tipo is TipoImportacion.asp else "Cuadros")

    fila_inicio = 1
    if titulo:
        activa.cell(row=1, column=1, value=titulo)
        fila_inicio = 2

    for indice, campo in enumerate(campos, start=1):
        activa.cell(row=fila_inicio, column=indice, value=campo.etiqueta)

    if encabezados is not None:
        for indice, titulo_columna in enumerate(encabezados, start=1):
            activa.cell(row=fila_inicio, column=indice, value=titulo_columna)

    for numero, fila in enumerate(filas, start=fila_inicio + 1):
        for indice, campo in enumerate(campos, start=1):
            valor = fila.get(campo.nombre)
            if isinstance(valor, (date, datetime)) or valor is None:
                activa.cell(row=numero, column=indice, value=valor)
            else:
                activa.cell(row=numero, column=indice, value=valor)

    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()
