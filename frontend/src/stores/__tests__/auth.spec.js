import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

const { loginApiMock, meApiMock, logoutApiMock, renovarSesionMock } = vi.hoisted(() => ({
  loginApiMock: vi.fn(),
  meApiMock: vi.fn(),
  logoutApiMock: vi.fn(),
  renovarSesionMock: vi.fn(),
}))

vi.mock('../../api/auth', () => ({
  authApi: {
    login: loginApiMock,
    me: meApiMock,
    logout: logoutApiMock,
  },
}))

vi.mock('../../api/index', () => ({
  renovarSesion: renovarSesionMock,
}))

import { clearTokens, getAccessToken, getRefreshToken, setAccessToken, setRefreshToken } from '../../api/token'
import { useAuthStore } from '../auth'

describe('store de autenticación', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    clearTokens()
    sessionStorage.clear()
    vi.clearAllMocks()
  })

  it('login correcto guarda tokens, usuario y rol', async () => {
    loginApiMock.mockResolvedValue({
      data: { access_token: 'access-1', refresh_token: 'refresh-1' },
    })
    meApiMock.mockResolvedValue({
      data: { username: 'admin', rol: 'admin', cuadro: null },
    })

    const auth = useAuthStore()
    await auth.login('admin', 'ClaveSeguraCI123')

    expect(loginApiMock).toHaveBeenCalledWith({ username: 'admin', password: 'ClaveSeguraCI123' })
    expect(getAccessToken()).toBe('access-1')
    expect(getRefreshToken()).toBe('refresh-1')
    expect(auth.usuario.username).toBe('admin')
    expect(auth.rol).toBe('admin')
    expect(auth.esAdmin).toBe(true)
    expect(auth.esCuadro).toBe(false)
  })

  it('los getters de rol responden según el usuario cuadro', async () => {
    const auth = useAuthStore()
    auth.usuario = { username: 'cuadro1', rol: 'cuadro', cuadro: { nombre: 'Ana', apellidos: 'Pérez' } }

    expect(auth.rol).toBe('cuadro')
    expect(auth.esAdmin).toBe(false)
    expect(auth.esCuadro).toBe(true)
    expect(auth.nombreMostrado).toBe('Ana Pérez')
  })

  it('logout limpia estado y refresh token aunque falle la API', async () => {
    setAccessToken('access-1')
    setRefreshToken('refresh-1')
    logoutApiMock.mockRejectedValue(new Error('caído'))

    const auth = useAuthStore()
    auth.token = 'access-1'
    auth.usuario = { username: 'admin', rol: 'admin' }

    await auth.logout()

    expect(logoutApiMock).toHaveBeenCalledWith('refresh-1')
    expect(auth.token).toBeNull()
    expect(auth.usuario).toBeNull()
    expect(getAccessToken()).toBeNull()
    expect(getRefreshToken()).toBeNull()
  })

  it('login fallido no deja estado parcial', async () => {
    loginApiMock.mockResolvedValue({ data: {} })

    const auth = useAuthStore()
    await expect(auth.login('admin', 'mala')).rejects.toThrow('No se pudo iniciar sesión')

    expect(auth.token).toBeNull()
    expect(auth.usuario).toBeNull()
    expect(getAccessToken()).toBeNull()
    expect(getRefreshToken()).toBeNull()
    expect(meApiMock).not.toHaveBeenCalled()
  })
})
