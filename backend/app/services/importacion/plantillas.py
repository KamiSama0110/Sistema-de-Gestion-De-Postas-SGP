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

HOJA_DATOS = {
    TipoImportacion.asp: "ASP",
    TipoImportacion.cuadros: "Cuadros",
    TipoImportacion.cargos: "Cargos",
    TipoImportacion.postas: "Postas",
    TipoImportacion.turnos: "Turnos",
}

OPCIONES_SEXO = ["Masculino", "Femenino"]
OPCIONES_ESCOLARIDAD = [
    "Primaria",
    "Secundaria",
    "Preuniversitario",
    "Técnico Medio",
    "Universitario",
]
OPCIONES_ESTADO = ["Activo", "Suspendido", "Baja temporal", "Baja definitiva"]
OPCIONES_SI_NO = ["Sí", "No"]
OPCIONES_AMBITO = ["ASP", "Cuadro", "Ambos"]
OPCIONES_TIPO_POSTA = ["Interior", "Perimetral", "Móvil", "Punto crítico"]

TITULO_LISTA = "Sí/No"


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


def _listas(
    tipo: TipoImportacion, cargos: list[str], postas: list[str]
) -> list[tuple[str, list[str]]]:
    """Listas desplegables de cada plantilla, en orden de columna."""
    if tipo is TipoImportacion.asp:
        return [
            ("Cargo", cargos),
            ("Sexo", OPCIONES_SEXO),
            ("Escolaridad", OPCIONES_ESCOLARIDAD),
            ("Estado", OPCIONES_ESTADO),
        ]
    if tipo is TipoImportacion.cuadros:
        return [
            ("Cargo", cargos),
            ("Sexo", OPCIONES_SEXO),
            (TITULO_LISTA, OPCIONES_SI_NO),
        ]
    if tipo is TipoImportacion.cargos:
        return [("Ámbito", OPCIONES_AMBITO), (TITULO_LISTA, OPCIONES_SI_NO)]
    if tipo is TipoImportacion.postas:
        return [("Tipo", OPCIONES_TIPO_POSTA), (TITULO_LISTA, OPCIONES_SI_NO)]
    return [("Posta", postas), (TITULO_LISTA, OPCIONES_SI_NO)]


def _hoja_listas(
    libro: Workbook, columnas: list[tuple[str, list[str]]]
) -> dict[str, str]:
    """Escribe la hoja oculta de listas y devuelve el rango de cada una."""
    hoja = libro.create_sheet("Listas")
    rangos: dict[str, str] = {}

    for indice, (titulo, valores) in enumerate(columnas, start=1):
        letra = get_column_letter(indice)
        hoja.cell(row=1, column=indice, value=titulo).font = Font(bold=True)
        for fila, valor in enumerate(valores, start=2):
            hoja.cell(row=fila, column=indice, value=valor)
        hoja.column_dimensions[letra].width = 24
        if valores:
            # Sin el "=" inicial: openpyxl lo agregaría dos veces.
            rangos[titulo] = f"Listas!${letra}$2:${letra}${len(valores) + 1}"

    hoja.sheet_state = "hidden"
    return rangos


def _instrucciones(hoja, tipo: TipoImportacion, campos: tuple[Campo, ...]) -> None:
    hoja.column_dimensions["A"].width = 4
    hoja.column_dimensions["B"].width = 26
    hoja.column_dimensions["C"].width = 70

    titulos = {
        TipoImportacion.asp: "Importar ASP",
        TipoImportacion.cuadros: "Importar cuadros",
        TipoImportacion.cargos: "Importar cargos",
        TipoImportacion.postas: "Importar postas",
        TipoImportacion.turnos: "Importar turnos",
    }
    hoja["B2"] = titulos[tipo]
    hoja["B2"].font = Font(bold=True, size=14)

    lineas = [
        "Una fila por registro. No cambies los nombres de las columnas.",
        "Las columnas obligatorias deben tener valor en todas las filas.",
        "Las filas con errores no se importan; el resto sí.",
    ]
    if tipo is TipoImportacion.asp:
        lineas += [
            "El cargo debe existir antes en el catálogo de Cargos "
            "(ámbito ASP o Ambos).",
            "Si Excel te quita los ceros de la izquierda del CI, formatea la columna como Texto.",
            "Las fechas se escriben como DD/MM/AAAA.",
            "El estado puede ser Activo, Suspendido, Baja temporal o Baja definitiva. "
            "Si se deja vacío, la persona se crea como Activa.",
            "El CI debe coincidir con la fecha de nacimiento y el sexo.",
        ]
    elif tipo is TipoImportacion.cuadros:
        lineas += [
            "El cargo debe existir antes en el catálogo de Cargos "
            "(ámbito Cuadro o Ambos).",
            "Si Excel te quita los ceros de la izquierda del CI, formatea la columna como Texto.",
            "El CI no puede estar repetido en el archivo ni pertenecer a otro cuadro.",
            "La importación no crea cuentas de acceso: el usuario y la contraseña "
            "se asignan después, a mano, desde la ficha del cuadro.",
        ]
    elif tipo is TipoImportacion.cargos:
        lineas += [
            "El nombre del cargo es único en todo el catálogo. Un nombre repetido "
            "es un error: nunca se actualiza el cargo existente.",
            "Si el cargo existe con otro ámbito, cámbiale el ámbito en Cargos en "
            "lugar de crear un duplicado.",
            "El ámbito puede ser ASP, Cuadro o Ambos. Si se deja vacío, se crea "
            "como Ambos.",
            "Si la columna Activo se deja vacía, el cargo se crea activo.",
        ]
    elif tipo is TipoImportacion.postas:
        lineas += [
            "El nombre de la posta es único. Si ya existe, la fila es un error: la "
            "importación no actualiza postas existentes.",
            "El tipo puede ser Interior, Perimetral, Móvil o Punto crítico.",
            "Si la columna Activa se deja vacía, la posta se crea activa.",
            "Los turnos de cada posta se importan aparte, desde Turnos.",
        ]
    else:
        lineas += [
            "La posta debe existir antes y estar activa. La importación no crea postas.",
            "Las horas se escriben como HH:MM (por ejemplo 08:00). Si el turno "
            "termina al día siguiente, escribe la hora de fin normal (20:00-08:00).",
            "La hora de inicio y la de fin no pueden ser iguales.",
            "ASP requeridos es un número entero de 1 a 100. Si se deja vacío, se "
            "asume 1.",
            "El campo «cruza medianoche» no se importa: el sistema lo calcula solo.",
        ]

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
    if tipo is TipoImportacion.cuadros:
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
    if tipo is TipoImportacion.cargos:
        return {
            "nombre": "Jefe de turno",
            "descripcion": "Ejemplo: borre esta fila antes de importar.",
            "ambito": "Ambos",
            "activo": "Sí",
        }
    if tipo is TipoImportacion.postas:
        return {
            "nombre": "Posta Central",
            "tipo": "Interior",
            "ubicacion": "Edificio A, planta baja",
            "descripcion": "Ejemplo: borre esta fila antes de importar.",
            "observaciones": "",
            "activa": "Sí",
        }
    return {
        "posta": "Posta Central",
        "nombre": "Diurno",
        "hora_inicio": "08:00",
        "hora_fin": "20:00",
        "asp_requeridos": "2",
        "activo": "Sí",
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


def generar_plantilla(
    tipo: TipoImportacion,
    cargos: list[str] | None = None,
    postas: list[str] | None = None,
) -> bytes:
    campos = campos_de(tipo)
    libro = Workbook()
    hoja = libro.active
    hoja.title = HOJA_DATOS[tipo]

    _encabezado(hoja, campos)
    _anchos(hoja, [c.etiqueta for c in campos])

    ultima_columna = get_column_letter(len(campos))
    hoja.auto_filter.ref = f"A1:{ultima_columna}1"

    for indice, campo in enumerate(campos, start=1):
        columna = get_column_letter(indice)
        if campo.nombre == "ci":
            for fila in range(2, MAX_FILAS_PLANTILLA + 2):
                hoja.cell(row=fila, column=indice).number_format = "@"
        elif campo.nombre in ("fecha_nacimiento", "fecha_ingreso"):
            for fila in range(2, MAX_FILAS_PLANTILLA + 2):
                hoja[f"{columna}{fila}"].number_format = "DD/MM/YYYY"
        elif campo.nombre in ("hora_inicio", "hora_fin"):
            for fila in range(2, MAX_FILAS_PLANTILLA + 2):
                hoja[f"{columna}{fila}"].number_format = "HH:MM"

    columnas = {c.nombre: get_column_letter(i) for i, c in enumerate(campos, start=1)}

    _instrucciones(libro.create_sheet("Instrucciones"), tipo, campos)
    _hoja_ejemplo(libro, tipo, campos)

    # La hoja de listas va al final para que el archivo abra en los datos.
    rangos = _hoja_listas(libro, _listas(tipo, list(cargos or []), list(postas or [])))

    validaciones = {
        "sexo": ("Sexo", "Elija Masculino o Femenino."),
        "nivel_escolaridad": ("Escolaridad", "Elija un nivel de escolaridad de la lista."),
        "estado": ("Estado", "Elija un estado de la lista."),
        "cargo": ("Cargo", "Elija un cargo del catálogo. Si falta, créelo primero en Cargos."),
        "sin_guardia_vie_dom": (TITULO_LISTA, "Elija Sí o No."),
        "activo": (TITULO_LISTA, "Elija Sí o No."),
        "activa": (TITULO_LISTA, "Elija Sí o No."),
        "ambito": ("Ámbito", "Elija ASP, Cuadro o Ambos."),
        "tipo": ("Tipo", "Elija un tipo de posta de la lista."),
        "posta": ("Posta", "Elija una posta activa del catálogo."),
    }
    for nombre, (lista, mensaje) in validaciones.items():
        if nombre not in columnas or lista not in rangos:
            continue
        _validacion(hoja, rangos[lista], [columnas[nombre]], mensaje)

    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


NOMBRE_PLANTILLA = {
    TipoImportacion.asp: "plantilla_asp.xlsx",
    TipoImportacion.cuadros: "plantilla_cuadros.xlsx",
    TipoImportacion.cargos: "plantilla_cargos.xlsx",
    TipoImportacion.postas: "plantilla_postas.xlsx",
    TipoImportacion.turnos: "plantilla_turnos.xlsx",
}


def nombre_plantilla(tipo: TipoImportacion) -> str:
    return NOMBRE_PLANTILLA[tipo]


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
