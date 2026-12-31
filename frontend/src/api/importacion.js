import api from './index'

const NOMBRE_POR_DEFECTO = {
  asp: 'plantilla_asp.xlsx',
  cuadros: 'plantilla_cuadros.xlsx',
  cargos: 'plantilla_cargos.xlsx',
  postas: 'plantilla_postas.xlsx',
  turnos: 'plantilla_turnos.xlsx',
}

function nombreDeCabecera(headers, porDefecto) {
  const disposicion = headers?.['content-disposition'] || ''
  const coincidencia = /filename="?([^";]+)"?/i.exec(disposicion)
  return coincidencia ? coincidencia[1] : porDefecto
}

function descargar(blob, nombre) {
  const url = URL.createObjectURL(blob)
  const enlace = document.createElement('a')
  enlace.href = url
  enlace.download = nombre
  document.body.appendChild(enlace)
  enlace.click()
  enlace.remove()
  URL.revokeObjectURL(url)
}

/**
 * Con `responseType: 'blob'`, un error del servidor llega como Blob; se
 * convierte de vuelta a JSON para que `normalizeApiError` muestre el mensaje.
 */
async function leerErrorComoJson(error) {
  const datos = error?.response?.data
  if (datos instanceof Blob) {
    try {
      error.response.data = JSON.parse(await datos.text())
    } catch {
      /* Se conserva el error original */
    }
  }
  throw error
}

export const importacionApi = {
  async plantilla(tipo) {
    const respuesta = await api
      .get(`/importaciones/${tipo}/plantilla`, { responseType: 'blob' })
      .catch(leerErrorComoJson)
    descargar(respuesta.data, nombreDeCabecera(respuesta.headers, NOMBRE_POR_DEFECTO[tipo]))
  },

  validar(tipo, archivo) {
    const datos = new FormData()
    datos.append('archivo', archivo)
    // Sin Content-Type explícito: el navegador agrega el boundary del multipart.
    return api.post(`/importaciones/${tipo}/validar`, datos, {
      headers: { 'Content-Type': undefined },
    })
  },

  confirmar(tipo, archivo) {
    const datos = new FormData()
    datos.append('archivo', archivo)
    return api.post(`/importaciones/${tipo}/confirmar`, datos, {
      headers: { 'Content-Type': undefined },
    })
  },

  async errores(tipo, filas) {
    const respuesta = await api
      .post(`/importaciones/${tipo}/errores`, { filas }, { responseType: 'blob' })
      .catch(leerErrorComoJson)
    descargar(respuesta.data, nombreDeCabecera(respuesta.headers, `errores_${tipo}.xlsx`))
  },
}
