import { beforeEach, describe, expect, it, vi } from 'vitest'

const { warningMock, errorMock } = vi.hoisted(() => ({
  warningMock: vi.fn(),
  errorMock: vi.fn(),
}))

vi.mock('../../composables/useToast', () => ({
  useToast: () => ({ warning: warningMock, error: errorMock, success: vi.fn(), info: vi.fn() }),
}))

async function cargarCliente() {
  vi.resetModules()
  vi.clearAllMocks()
  sessionStorage.clear()

  const originalLocation = window.location
  Object.defineProperty(window, 'location', {
    configurable: true,
    value: { href: 'http://localhost/' },
  })

  const token = await import('../token')
  token.clearTokens()
  const mod = await import('../index')
  const api = mod.default

  const adapter = vi.fn(async (config) => {
    const url = config.url || ''
    if (url.includes('/auth/refresh')) {
      return {
        data: { access_token: 'access-nuevo', refresh_token: 'refresh-nuevo' },
        status: 200,
        statusText: 'OK',
        headers: {},
        config,
      }
    }
    return {
      data: { ok: true, url },
      status: 200,
      statusText: 'OK',
      headers: {},
      config,
    }
  })
  api.defaults.adapter = adapter

  return { api, token, adapter, originalLocation, renovarSesion: mod.renovarSesion }
}

describe('interceptor de autenticación', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('ante 401 llama a refresh y repite la petición original', async () => {
    const { api, token, adapter } = await cargarCliente()
    token.setAccessToken('access-viejo')
    token.setRefreshToken('refresh-viejo')

    const respuesta = await api.interceptors.response.handlers[0].rejected({
      config: { url: '/asp', headers: {}, method: 'get' },
      response: { status: 401 },
    })

    const urls = adapter.mock.calls.map(([config]) => config.url)
    expect(urls.filter((u) => String(u).includes('/auth/refresh'))).toHaveLength(1)
    expect(urls.filter((u) => u === '/asp')).toHaveLength(1)
    expect(token.getAccessToken()).toBe('access-nuevo')
    expect(token.getRefreshToken()).toBe('refresh-nuevo')
    expect(respuesta.data.url).toBe('/asp')
  })

  it('tres 401 simultáneos generan una sola llamada a refresh', async () => {
    const { api, token, adapter } = await cargarCliente()
    token.setAccessToken('access-viejo')
    token.setRefreshToken('refresh-viejo')

    let resolver
    adapter.mockImplementation((config) => {
      const url = config.url || ''
      if (url.includes('/auth/refresh')) {
        return new Promise((resolve) => {
          resolver = () =>
            resolve({
              data: { access_token: 'access-nuevo', refresh_token: 'refresh-nuevo' },
              status: 200,
              statusText: 'OK',
              headers: {},
              config,
            })
        })
      }
      return Promise.resolve({
        data: { ok: true, url },
        status: 200,
        statusText: 'OK',
        headers: {},
        config,
      })
    })

    const rechazos = [1, 2, 3].map((n) =>
      api.interceptors.response.handlers[0].rejected({
        config: { url: `/recurso-${n}`, headers: {}, method: 'get' },
        response: { status: 401 },
      }),
    )

    await Promise.resolve()
    await Promise.resolve()
    const urlsAntes = adapter.mock.calls.map(([config]) => config.url)
    expect(urlsAntes.filter((u) => String(u).includes('/auth/refresh'))).toHaveLength(1)

    resolver()
    const respuestas = await Promise.all(rechazos)

    const urls = adapter.mock.calls.map(([config]) => config.url)
    expect(urls.filter((u) => String(u).includes('/auth/refresh'))).toHaveLength(1)
    expect(urls.filter((u) => String(u).startsWith('/recurso-'))).toHaveLength(3)
    expect(respuestas.map((r) => r.data.url).sort()).toEqual(['/recurso-1', '/recurso-2', '/recurso-3'])
  })

  it('la restauración de sesión comparte el single-flight del interceptor', async () => {
    const { api, token, adapter, renovarSesion } = await cargarCliente()
    token.setRefreshToken('refresh-viejo')

    await Promise.all([
      renovarSesion(),
      api.interceptors.response.handlers[0].rejected({
        config: { url: '/asp', headers: {}, method: 'get' },
        response: { status: 401 },
      }),
    ])

    const urls = adapter.mock.calls.map(([config]) => config.url)
    expect(urls.filter((u) => String(u).includes('/auth/refresh'))).toHaveLength(1)
    expect(token.getAccessToken()).toBe('access-nuevo')
  })

  it('si el refresh falla cierra la sesión y no hay bucle infinito', async () => {
    const { api, token, adapter } = await cargarCliente()
    token.setAccessToken('access-viejo')
    token.setRefreshToken('refresh-viejo')

    adapter.mockImplementation((config) => {
      const url = config.url || ''
      if (url.includes('/auth/refresh')) {
        return Promise.reject({ config, response: { status: 401 } })
      }
      return Promise.resolve({ data: { ok: true, url }, status: 200, statusText: 'OK', headers: {}, config })
    })

    await expect(
      api.interceptors.response.handlers[0].rejected({
        config: { url: '/asp', headers: {}, method: 'get' },
        response: { status: 401 },
      }),
    ).rejects.toBeDefined()

    const urls = adapter.mock.calls.map(([config]) => config.url)
    expect(urls.filter((u) => String(u).includes('/auth/refresh'))).toHaveLength(1)
    expect(urls.filter((u) => u === '/asp')).toHaveLength(0)
    expect(token.getAccessToken()).toBeNull()
    expect(token.getRefreshToken()).toBeNull()
    expect(window.location.href).toBe('/login')
  })
})
