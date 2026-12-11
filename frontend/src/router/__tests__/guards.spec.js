import { beforeEach, describe, expect, it, vi } from 'vitest'

const { warningMock } = vi.hoisted(() => ({
  warningMock: vi.fn(),
}))

vi.mock('../../composables/useToast', () => ({
  useToast: () => ({ warning: warningMock, error: vi.fn(), success: vi.fn(), info: vi.fn() }),
}))

async function cargarRouter() {
  vi.resetModules()
  vi.clearAllMocks()
  sessionStorage.clear()

  const piniaMod = await import('pinia')
  const pinia = piniaMod.createPinia()
  piniaMod.setActivePinia(pinia)

  const tokenMod = await import('../../api/token')
  tokenMod.clearTokens()

  const authMod = await import('../../stores/auth')
  const auth = authMod.useAuthStore()
  const routerMod = await import('../index')

  return { router: routerMod.default, auth, token: tokenMod, pinia }
}

describe('guards del router', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    sessionStorage.clear()
  })

  it('sin sesión redirige una ruta protegida a login', async () => {
    const { router } = await cargarRouter()

    await router.push('/asp')
    await router.isReady()

    expect(router.currentRoute.value.name).toBe('login')
  })

  it('rol sin permiso es redirigido a su ruta por defecto', async () => {
    const { router, auth, token } = await cargarRouter()
    token.setAccessToken('access')
    token.setRefreshToken('refresh')
    auth.usuario = { username: 'cuadro1', rol: 'cuadro' }

    await router.push('/asp')
    await router.isReady()

    expect(router.currentRoute.value.name).toBe('mis-guardias')
    expect(warningMock).toHaveBeenCalled()
  })

  it('admin accede a ruta de admin', async () => {
    const { router, auth, token } = await cargarRouter()
    token.setAccessToken('access')
    token.setRefreshToken('refresh')
    auth.usuario = { username: 'admin', rol: 'admin' }

    await router.push('/asp')
    await router.isReady()

    expect(router.currentRoute.value.name).toBe('asp')
  })
})
