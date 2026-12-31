"""Lectura del libro de Excel: encabezados, filas y conversión de celdas.

El archivo se carga en memoria (`BytesIO`) y en modo `read_only` + `data_only`
para no depender de fórmulas: si una fórmula nunca se calculó en Excel, la
celda llega vacía y se reporta como tal, nunca como un dato inventado.
"""

import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any, Iterator

from openpyxl import load_workbook
from openpyxl.utils.datetime import from_excel

from app.services.importacion.campos import Campo, campos_de
from app.services.importacion.normalizacion import clave
from app.schemas.importacion import TipoImportacion

MAX_FILAS = 2000
MAX_BYTES = 2 * 1024 * 1024
HOJAS = {
    TipoImportacion.asp: ("ASP", "Datos"),
    TipoImportacion.cuadros: ("Cuadros", "Datos"),
    TipoImportacion.cargos: ("Cargos", "Datos"),
    TipoImportacion.postas: ("Postas", "Datos"),
    TipoImportacion.turnos: ("Turnos", "Datos"),
}

FORMATOS_FECHA = (
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%Y-%m-%d",
    "%d/%m/%y",
    "%d-%m-%y",
    "%Y/%m/%d",
    "%d.%m.%Y",
)

EXTENSIONES_VALIDAS = {".xlsx"}


class ErrorArchivo(ValueError):
    """Error que invalida el archivo completo, no una fila."""


@dataclass
class Fila:
    numero: int
    valores: dict[str, Any] = field(default_factory=dict)


@dataclass
class Tabla:
    columnas: dict[str, int]
    filas: list[Fila]


def validar_archivo(nombre: str | None, contenido: bytes) -> None:
    if not contenido:
        raise ErrorArchivo("El archivo está vacío.")
    if len(contenido) > MAX_BYTES:
        raise ErrorArchivo("El archivo supera el tamaño máximo de 2 MB.")
    if nombre:
        nombre = nombre.strip().lower()
        if not any(nombre.endswith(ext) for ext in EXTENSIONES_VALIDAS):
            raise ErrorArchivo(
                "Solo se aceptan archivos .xlsx. Si el archivo es .xls, ábrelo en "
                "Excel y usa «Guardar como» para convertirlo."
            )


def leer_tabla(contenido: bytes, tipo: TipoImportacion) -> Tabla:
    """Abre el libro y devuelve las filas con sus valores crudos por campo."""
    campos = campos_de(tipo)
    try:
        libro = load_workbook(
            io.BytesIO(contenido),
            read_only=True,
            data_only=True,
            keep_links=False,
        )
    except (zipfile.BadZipFile, OSError, ValueError, KeyError) as exc:
        raise ErrorArchivo("El archivo no es un Excel válido.") from exc

    try:
        hoja = _elegir_hoja(libro, tipo, campos)
        return _leer_hoja(hoja, campos)
    finally:
        libro.close()


def _elegir_hoja(libro, tipo: TipoImportacion, campos: tuple[Campo, ...]):
    for nombre in HOJAS[tipo]:
        if nombre in libro.sheetnames:
            candidata = libro[nombre]
            if _puntuar_encabezado(candidata, campos):
                return candidata

    # El usuario pudo renombrar la hoja: se busca la que mejor puntúe.
    mejor, mejor_puntaje = None, 0
    for hoja in libro.worksheets:
        puntaje = _puntuar_encabezado(hoja, campos)
        if puntaje > mejor_puntaje:
            mejor, mejor_puntaje = hoja, puntaje
    if mejor is None:
        raise ErrorArchivo(
            "No se encontró la fila de encabezados. Descarga la plantilla y usa "
            "sus mismas columnas."
        )
    return mejor


def _normalizar_encabezado(valor: Any) -> str:
    if valor is None:
        return ""
    return clave(str(valor)).rstrip(" .:")


def _alias(campo: Campo) -> set[str]:
    return {_normalizar_encabezado(alias) for alias in (*campo.alias, campo.nombre, campo.etiqueta)}


def _mapa_alias(campos: tuple[Campo, ...]) -> dict[str, str]:
    mapa: dict[str, str] = {}
    for campo in campos:
        for alias in _alias(campo):
            mapa.setdefault(alias, campo.nombre)
    return mapa


def _puntuar_encabezado(hoja, campos: tuple[Campo, ...]) -> int:
    mapa = _mapa_alias(campos)
    mejor = 0
    for fila in _primeras_filas(hoja, 15):
        encontrados = {mapa.get(_normalizar_encabezado(v)) for v in fila}
        encontrados.discard(None)
        mejor = max(mejor, len(encontrados))
    return mejor


def _primeras_filas(hoja, limite: int) -> Iterator[tuple]:
    for indice, fila in enumerate(hoja.iter_rows(values_only=True), start=1):
        yield fila
        if indice >= limite:
            break


def _leer_hoja(hoja, campos: tuple[Campo, ...]) -> Tabla:
    mapa = _mapa_alias(campos)
    iterador = hoja.iter_rows(values_only=True)

    buffer: list[tuple] = []
    for fila in iterador:
        buffer.append(fila)
        if len(buffer) >= 15:
            break

    indice_encabezado, columnas = _detectar_encabezado(buffer, mapa, campos)
    if indice_encabezado is None:
        raise ErrorArchivo(
            "No se encontró la fila de encabezados. Descarga la plantilla y usa "
            "sus mismas columnas."
        )

    faltantes = [c.etiqueta for c in campos if c.obligatorio and c.nombre not in columnas]
    if faltantes:
        raise ErrorArchivo("Faltan columnas obligatorias: " + ", ".join(faltantes) + ".")

    filas: list[Fila] = []
    numero = indice_encabezado + 1

    pendientes = buffer[indice_encabezado + 1 :]
    for fila in pendientes:
        _procesar(fila, numero, columnas, filas)
        numero += 1

    for fila in iterador:
        _procesar(fila, numero, columnas, filas)
        numero += 1

    if len(filas) > MAX_FILAS:
        raise ErrorArchivo(
            f"El archivo tiene más de {MAX_FILAS} filas. Divídelo en varios archivos."
        )

    return Tabla(columnas=columnas, filas=filas)


def _detectar_encabezado(
    filas: list[tuple], mapa: dict[str, str], campos: tuple[Campo, ...]
) -> tuple[int | None, dict[str, int]]:
    mejor_indice, mejor_columnas, mejor_puntaje = None, {}, 0

    for indice, fila in enumerate(filas):
        columnas: dict[str, int] = {}
        for posicion, valor in enumerate(fila):
            nombre = mapa.get(_normalizar_encabezado(valor))
            if nombre and nombre not in columnas:
                columnas[nombre] = posicion
        if len(columnas) > mejor_puntaje:
            mejor_indice, mejor_columnas, mejor_puntaje = indice, columnas, len(columnas)

    # Dos columnas reconocidas ya identifican la tabla; una sola puede ser un título.
    if mejor_puntaje < 2:
        return None, {}
    return mejor_indice, mejor_columnas


def _fila_vacia(fila: tuple) -> bool:
    for valor in fila:
        if valor is None:
            continue
        if isinstance(valor, str) and not valor.strip():
            continue
        return False
    return True


def _procesar(fila: tuple, numero: int, columnas: dict[str, int], salida: list[Fila]) -> None:
    if _fila_vacia(fila):
        return
    valores = {
        nombre: fila[posicion] if posicion < len(fila) else None
        for nombre, posicion in columnas.items()
    }
    salida.append(Fila(numero=numero, valores=valores))


# --- Conversión de celdas -------------------------------------------------


def a_texto(valor: Any) -> str | None:
    if valor is None:
        return None
    if isinstance(valor, bool):
        return "Sí" if valor else "No"
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    texto = str(valor).replace("\u00a0", " ")
    texto = re.sub(r"\s+", " ", texto).strip()
    return texto or None


def a_ci(valor: Any) -> str:
    if valor is None:
        raise ValueError("Falta el CI.")
    if isinstance(valor, bool):
        raise ValueError("El CI debe ser numérico.")
    if isinstance(valor, int):
        texto = str(valor)
    elif isinstance(valor, float):
        if not valor.is_integer():
            raise ValueError("El CI debe ser numérico.")
        texto = str(int(valor))
    else:
        texto = str(valor).replace("\u00a0", " ").strip()
        texto = re.sub(r"\s+", "", texto)
        if texto.endswith(".0") and texto[:-2].isdigit():
            texto = texto[:-2]

    if not texto:
        raise ValueError("Falta el CI.")
    if not texto.isdigit():
        raise ValueError("El CI debe tener 11 dígitos numéricos.")
    # Excel convierte el CI en número y pierde los ceros de la izquierda.
    if len(texto) < 11:
        texto = texto.zfill(11)
    return texto


def a_fecha(valor: Any, etiqueta: str) -> date:
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        raise ValueError(f"Falta la {etiqueta.lower()}.")

    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor

    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        # Número de serie de Excel (sistema 1900).
        if not 1 <= float(valor) <= 80000:
            raise ValueError(
                f"{etiqueta}: no es una fecha válida. Use el formato DD/MM/AAAA."
            )
        convertida = from_excel(valor)
        return convertida.date() if isinstance(convertida, datetime) else convertida

    if isinstance(valor, str):
        texto = valor.strip()
        # "15/03/1990 0:00" o "1990-03-15T00:00:00"
        if " " in texto:
            texto = texto.split(" ", 1)[0]
        if "T" in texto:
            texto = texto.split("T", 1)[0]
        for formato in FORMATOS_FECHA:
            try:
                return datetime.strptime(texto, formato).date()
            except ValueError:
                continue
        raise ValueError(
            f"{etiqueta}: no es una fecha válida. Use el formato DD/MM/AAAA."
        )

    raise ValueError(f"{etiqueta}: no es una fecha válida. Use el formato DD/MM/AAAA.")


def a_hora(valor: Any, etiqueta: str) -> time:
    """Acepta una hora real, "HH:MM", "8:30" o una fracción del día (0-1)."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        raise ValueError(f"Falta la {etiqueta.lower()}.")

    if isinstance(valor, datetime):
        return valor.time().replace(microsecond=0)
    if isinstance(valor, time):
        return valor.replace(microsecond=0)
    if isinstance(valor, timedelta):
        return (datetime.min + valor).time()

    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        # Excel guarda las horas como fracción de un día (0.5 = 12:00).
        if not 0 <= float(valor) < 1:
            raise ValueError(
                f"{etiqueta}: no es una hora válida. Use el formato HH:MM."
            )
        minutos = round(float(valor) * 24 * 60)
        return time(hour=(minutos // 60) % 24, minute=minutos % 60)

    if isinstance(valor, str):
        texto = valor.strip().lower().replace("h", ":").replace(".", ":")
        if texto.endswith(":"):
            texto = texto[:-1]
        if " " in texto:  # "08:00:00 00:00" (como lo exporta Excel)
            texto = texto.split(" ", 1)[0]
        partes = texto.split(":")
        if len(partes) == 1 and partes[0].isdigit():
            partes.append("00")
        if len(partes) in (2, 3) and all(p.isdigit() for p in partes):
            try:
                return time(
                    hour=int(partes[0]),
                    minute=int(partes[1]),
                    second=int(partes[2]) if len(partes) == 3 else 0,
                )
            except ValueError:
                pass
        raise ValueError(f"{etiqueta}: no es una hora válida. Use el formato HH:MM.")

    raise ValueError(f"{etiqueta}: no es una hora válida. Use el formato HH:MM.")


def a_entero(valor: Any, etiqueta: str) -> int:
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        raise ValueError(f"Falta la {etiqueta.lower()}.")
    if isinstance(valor, bool):
        raise ValueError(f"{etiqueta}: debe ser un número entero.")
    if isinstance(valor, int):
        return valor
    if isinstance(valor, float):
        if not valor.is_integer():
            raise ValueError(f"{etiqueta}: debe ser un número entero.")
        return int(valor)
    if isinstance(valor, str):
        texto = valor.strip()
        if texto.lstrip("-").isdigit():
            return int(texto)
    raise ValueError(f"{etiqueta}: debe ser un número entero.")
