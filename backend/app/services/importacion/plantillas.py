"""Generación de la plantilla de importación y del Excel de errores."""

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from app.schemas.importacion import FilaPreview, TipoImportacion
from app.services.importacion.campos import Campo, campos_de


MAX_FILAS_PLANTILLA = 2000
COLOR_ENCABEZADO = "1F4E78"
COLOR_ERROR = "F8CBAD"


def _encabezado(hoja, campos: tuple[Campo, ...], extra: tuple[str, ...] = ()) -> None:
    relleno = PatternFill("solid", fgColor=COLOR_ENCABEZADO)
    fuente = Font(bold=True, color="FFFFFF")
    for indice, titulo in enumerate((*extra, *(c.etiqueta for c in campos)), start=1):
        celda = hoja.cell(row=1, column=indice, value=titulo)
        celda.fill = relleno
        celda.font = fuente
        celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    hoja.freeze_panes = "A2"


def _anchos(hoja, titulos: list[str]) -> None:
    for indice, titulo in enumerate(titulos, start=1):
        hoja.column_dimensions[get_column_letter(indice)].width = max(12, min(38, len(titulo) + 4))


def _texto_seguro(celda, texto: str) -> None:
    """Nunca deja que un texto se interprete como fórmula al abrir el archivo."""
    celda.value = texto
    if texto.startswith("="):
        celda.data_type = "s"


def _validacion(hoja, formula: str, columnas: list[str], mensaje: str, tipo: str = "list") -> None:
    if not columnas:
        return
    validacion = DataValidation(type=tipo, formula1=formula, allow_blank=True, showDropDown=False)
    validacion.error = mensaje
    validacion.errorTitle = "Valor no válido"
    validacion.prompt = mensaje
    validacion.promptTitle = "Opciones"
    hoja.add_data_validation(validacion)
    for columna in columnas:
        validacion.add(f"{columna}2:{columna}{MAX_FILAS_PLANTILLA + 1}")


def _hoja_listas(libro: Workbook, tipo: TipoImportacion, cargos: list[str]) -> None:
    hoja = libro.create_sheet("Listas")
    columnas = [("Cargo", cargos)]
    columnas.append(("Sexo", ["Masculino", "Femenino"]))
    if tipo is TipoImportacion.asp:
        columnas.append(
            (
                "Escolaridad",
                ["Primaria", "Secundaria", "Preuniversitario", "Técnico Medio", "Universitario"],
            )
        )
        columnas.append(
            ("Estado", ["Activo", "Suspendido", "Baja temporal", "Baja definitiva"])
        )
    else:
        columnas.append(("Activo", ["Sí", "No"]))

    for indice, (titulo, valores) in enumerate(columnas, start=1):
        hoja.cell(row=1, column=indice, value=titulo).font = Font(bold=True)
        for fila, valor in enumerate(valores, start=2):
            hoja.cell(row=fila, column=indice, value=valor)
        hoja.column_dimensions[get_column_letter(indice)].width = 24

    hoja.sheet_state = "hidden"


def _instrucciones(hoja, tipo: TipoImportacion, campos: tuple[Campo, ...]) -> None:
    hoja.column_dimensions["A"].width = 4
    hoja.column_dimensions["B"].width = 26
    hoja.column_dimensions["C"].width = 70

    titulo = "Importar ASP" if tipo is TipoImportacion.asp else "Importar cuadros"
    hoja["B2"] = titulo
    hoja["B2"].font = Font(bold=True, size=14)

    lineas = [
        "Una fila por persona. No cambies los nombres de las columnas.",
        "Las columnas obligatorias deben tener valor en todas las filas.",
        "Las filas con errores no se importan; el resto sí.",
        "El cargo debe existir antes en el catálogo de Cargos "
        f"({'ámbito ASP o Ambos' if tipo is TipoImportacion.asp else 'ámbito Cuadro o Ambos'}).",
        "Si Excel te quita los ceros de la izquierda del CI, formatea la columna como Texto.",
        "Las fechas se escriben como DD/MM/AAAA.",
    ]
    if tipo is TipoImportacion.asp:
        lineas.append(
            "El estado puede ser Activo, Suspendido, Baja temporal o Baja definitiva. "
            "Si se deja vacío, la persona se crea como Activa."
        )
        lineas.append("El CI debe coincidir con la fecha de nacimiento y el sexo.")
    else:
        lineas.append(
            "El CI no puede estar repetido en el archivo ni pertenecer a otro cuadro."
        )
        lineas.append(
            "La importación no crea cuentas de acceso: el usuario y la contraseña "
            "se asignan después, a mano, desde la ficha del cuadro."
        )

    fila = 4
    for texto in lineas:
        hoja.cell(row=fila, column=2, value="•")
        celda = hoja.cell(row=fila, column=3, value=texto)
        celda.alignment = Alignment(wrap_text=True, vertical="top")
        fila += 1

    fila += 1
    hoja.cell(row=fila, column=2, value="Columna").font = Font(bold=True)
    hoja.cell(row=fila, column=3, value="Detalle").font = Font(bold=True)
    fila += 1
    for campo in campos:
        hoja.cell(row=fila, column=2, value=campo.etiqueta)
        detalle = "Obligatoria" if campo.obligatorio else "Opcional"
        hoja.cell(row=fila, column=3, value=detalle)
        fila += 1


def ejemplo(tipo: TipoImportacion) -> dict[str, str]:
    if tipo is TipoImportacion.asp:
        return {
            "ci": "90010132345",
            "nombre": "Ana",
            "apellidos": "Pérez Gómez",
            "fecha_nacimiento": "01/01/1990",
            "sexo": "Femenino",
            "nivel_escolaridad": "Universitario",
            "cargo": "Oficial de guardia",
            "fecha_ingreso": "15/03/2015",
            "estado": "Activo",
            "telefono": "55512345",
            "direccion": "Calle 12 #345",
            "observaciones": "Ejemplo: borre esta fila antes de importar.",
        }
    return {
        "ci": "85031588765",
        "nombre": "Luis",
        "apellidos": "Martínez Ruiz",
        "sexo": "Masculino",
        "cargo": "Operador de cuadro",
        "area": "Cuadro de mando",
        "telefono": "55567890",
        "sin_guardia_vie_dom": "No",
        "activo": "Sí",
        "observaciones": "Ejemplo: borre esta fila antes de importar.",
    }


def _hoja_ejemplo(libro: Workbook, tipo: TipoImportacion, campos: tuple[Campo, ...]) -> None:
    hoja = libro.create_sheet("Ejemplo")
    _encabezado(hoja, campos)
    datos = ejemplo(tipo)
    for indice, campo in enumerate(campos, start=1):
        texto = datos.get(campo.nombre, "")
        largo = max(len(campo.etiqueta), len(texto)) + 4
        hoja.column_dimensions[get_column_letter(indice)].width = max(12, min(38, largo))
        if not texto:
            continue
        celda = hoja.cell(row=2, column=indice)
        if campo.nombre == "ci":
            celda.value = texto
            celda.data_type = "s"
            celda.number_format = "@"
        else:
            _texto_seguro(celda, texto)
    hoja.cell(row=2, column=len(campos) + 1, value="↑ Fila de ejemplo: bórrela.").font = Font(
        italic=True, color="808080"
    )


def generar_plantilla(tipo: TipoImportacion, cargos: list[str] | None = None) -> bytes:
    campos = campos_de(tipo)
    libro = Workbook()
    hoja = libro.active
    hoja.title = "ASP" if tipo is TipoImportacion.asp else "Cuadros"

    _encabezado(hoja, campos)
    _anchos(hoja, [c.etiqueta for c in campos])

    ultima_columna = get_column_letter(len(campos))
    hoja.auto_filter.ref = f"A1:{ultima_columna}1"

    for campo in campos:
        columna = get_column_letter(campos.index(campo) + 1)
        if campo.nombre == "ci":
            for fila in range(2, MAX_FILAS_PLANTILLA + 2):
                hoja.cell(row=fila, column=campos.index(campo) + 1).number_format = "@"
        if campo.nombre in ("fecha_nacimiento", "fecha_ingreso"):
            for fila in range(2, MAX_FILAS_PLANTILLA + 2):
                hoja[f"{columna}{fila}"].number_format = "DD/MM/YYYY"

    columnas = {c.nombre: get_column_letter(i) for i, c in enumerate(campos, start=1)}

    _validacion(hoja, '"Masculino,Femenino"', [columnas["sexo"]], "Elija Masculino o Femenino.")
    if tipo is TipoImportacion.asp:
        _validacion(
            hoja,
            '"Primaria,Secundaria,Preuniversitario,Técnico Medio,Universitario"',
            [columnas["nivel_escolaridad"]],
            "Elija un nivel de escolaridad de la lista.",
        )
        _validacion(
            hoja,
            '"Activo,Suspendido,Baja temporal,Baja definitiva"',
            [columnas["estado"]],
            "Elija un estado de la lista.",
        )
    else:
        _validacion(hoja, '"Sí,No"', [columnas["activo"]], "Elija Sí o No.")
        _validacion(
            hoja, '"Sí,No"', [columnas["sin_guardia_vie_dom"]], "Elija Sí o No."
        )

    if cargos:
        _validacion(
            hoja,
            f"Listas!$A$2:$A${len(cargos) + 1}",
            [columnas["cargo"]],
            "Elija un cargo del catálogo. Si falta, créelo primero en Cargos.",
        )

    _instrucciones(libro.create_sheet("Instrucciones"), tipo, campos)
    _hoja_ejemplo(libro, tipo, campos)
    _hoja_listas(libro, tipo, list(cargos or []))

    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def nombre_plantilla(tipo: TipoImportacion) -> str:
    return "plantilla_asp.xlsx" if tipo is TipoImportacion.asp else "plantilla_cuadros.xlsx"


def generar_errores(tipo: TipoImportacion, filas: list[FilaPreview]) -> bytes:
    campos = campos_de(tipo)
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Errores"

    extra = ("Fila", "Motivo")
    _encabezado(hoja, campos, extra)
    titulos = [*extra, *(c.etiqueta for c in campos)]
    _anchos(hoja, titulos)
    hoja.column_dimensions["B"].width = 55

    relleno = PatternFill("solid", fgColor=COLOR_ERROR)
    for indice, fila in enumerate(filas, start=2):
        celda_fila = hoja.cell(row=indice, column=1, value=fila.fila)
        celda_fila.alignment = Alignment(horizontal="center")
        motivo = " | ".join(fila.motivos) or "Error"
        celda_motivo = hoja.cell(row=indice, column=2)
        _texto_seguro(celda_motivo, motivo)
        celda_motivo.fill = relleno
        celda_motivo.alignment = Alignment(wrap_text=True, vertical="top")
        for posicion, campo in enumerate(campos, start=3):
            celda = hoja.cell(row=indice, column=posicion)
            texto = fila.valores.get(campo.nombre, "")
            if texto:
                _texto_seguro(celda, texto)
            if campo.nombre == "ci":
                celda.number_format = "@"

    hoja.auto_filter.ref = f"A1:{get_column_letter(len(titulos))}{max(len(filas) + 1, 2)}"
    hoja.freeze_panes = "C2"

    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()
