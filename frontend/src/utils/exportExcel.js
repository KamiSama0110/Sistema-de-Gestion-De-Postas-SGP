import * as XLSX from 'xlsx'

const LONGITUD_MAXIMA_HOJA = 31
const LONGITUD_MAXIMA_ARCHIVO = 80

function sanitizar(valor) {
  return String(valor || '')
    .replace(/[^\p{L}\p{N} ._-]/gu, '_')
    .trim()
}

function nombreHoja(titulo) {
  return sanitizar(titulo).slice(0, LONGITUD_MAXIMA_HOJA) || 'Reporte'
}

function nombreArchivo(valor) {
  return sanitizar(valor).slice(0, LONGITUD_MAXIMA_ARCHIVO) || 'reporte'
}

/**
 * Construye un libro de Excel a partir de los datos ya cargados en pantalla.
 * No consulta a la API: reutiliza las mismas columnas y filas del reporte.
 */
export function construirLibroExcel({
  titulo,
  periodo = '',
  resumen = [],
  columnas = [],
  filas = [],
  nota = '',
}) {
  const encabezados = columnas.map((columna) => columna.label)
  const datos = filas.map((fila) =>
    columnas.map((columna) => {
      const valor = columna.fn ? columna.fn(fila[columna.key]) : fila[columna.key]
      return valor == null || valor === '' ? '' : valor
    }),
  )

  const filasAoa = [
    [titulo || 'Reporte'],
    ...(periodo ? [[periodo]] : []),
    [],
    ...resumen.map((item) => [item.label, item.value]),
    [],
    encabezados,
    ...datos,
  ]

  if (nota) {
    filasAoa.push([], [nota])
  }

  const hoja = XLSX.utils.aoa_to_sheet(filasAoa)
  const ultimaColumna = Math.max(encabezados.length - 1, 0)

  // El título, el período y la nota se extienden a lo ancho de la tabla.
  const combinaciones = []
  if (ultimaColumna > 0) {
    combinaciones.push({ s: { r: 0, c: 0 }, e: { r: 0, c: ultimaColumna } })
    if (periodo) {
      combinaciones.push({
        s: { r: 1, c: 0 },
        e: { r: 1, c: ultimaColumna },
      })
    }
    if (nota) {
      combinaciones.push({
        s: { r: filasAoa.length - 1, c: 0 },
        e: { r: filasAoa.length - 1, c: ultimaColumna },
      })
    }
  }
  if (combinaciones.length) hoja['!merges'] = combinaciones

  const ancho = encabezados.map((etiqueta, indice) => {
    const valores = datos.map((fila) => String(fila[indice] ?? '')).concat(String(etiqueta))
    return { wch: Math.min(60, Math.max(12, ...valores.map((v) => v.length + 2))) }
  })
  if (ancho.length) hoja['!cols'] = ancho

  const libro = XLSX.utils.book_new()
  XLSX.utils.book_append_sheet(libro, hoja, nombreHoja(titulo))
  return libro
}

/** Genera y descarga el archivo .xlsx en el navegador. */
export function exportarExcelArchivo(opciones) {
  const libro = construirLibroExcel(opciones)
  XLSX.writeFile(libro, `${nombreArchivo(opciones.nombreArchivo)}.xlsx`, {
    bookType: 'xlsx',
  })
}
