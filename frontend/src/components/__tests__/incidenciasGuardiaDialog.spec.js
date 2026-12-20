import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'

const { incidenciasMock } = vi.hoisted(() => ({ incidenciasMock: vi.fn() }))

vi.mock('vuetify', () => ({ useDisplay: () => ({ xs: false }) }))
vi.mock('../../api/auth', () => ({
  authApi: { login: vi.fn(), me: vi.fn(), logout: vi.fn() },
}))
vi.mock('../../api/index', () => ({ renovarSesion: vi.fn() }))
vi.mock('../../api/miGuardia', () => ({ miGuardiaApi: { incidencias: incidenciasMock } }))
vi.mock('../../api/incidenciaCuadro', () => ({ incidenciaCuadroApi: { listar: vi.fn() } }))

import IncidenciasGuardiaDialog from '../IncidenciasGuardiaDialog.vue'
import { useAuthStore } from '../../stores/auth'

const pasar = (tag) => ({ template: `<div><slot /></div>`, name: tag })

const stubs = {
  'v-dialog': pasar('v-dialog'),
  'v-card': pasar('v-card'),
  'v-card-title': pasar('v-card-title'),
  'v-card-text': pasar('v-card-text'),
  'v-card-actions': pasar('v-card-actions'),
  'v-spacer': { template: '<div />' },
  'v-tooltip': { template: '<div><slot name="activator" :props="{}" /><slot /></div>' },
  'v-btn': { props: ['disabled'], template: '<button :disabled="disabled"><slot /></button>' },
  'v-icon': { template: '<span><slot /></span>' },
  'v-progress-circular': { template: '<div />' },
  'v-chip': { template: '<span><slot /></span>' },
  'v-text-field': { template: '<div />' },
  'v-select': { template: '<div />' },
  'v-textarea': { template: '<div />' },
  'v-alert': pasar('v-alert'),
}

function fechaAyer() {
  const fecha = new Date()
  fecha.setDate(fecha.getDate() - 1)
  return `${fecha.getFullYear()}-${String(fecha.getMonth() + 1).padStart(2, '0')}-${String(
    fecha.getDate(),
  ).padStart(2, '0')}`
}

function registrarHabilitado() {
  const boton = [...document.body.querySelectorAll('button')].find((b) =>
    b.textContent.includes('Registrar'),
  )
  return boton ? !boton.hasAttribute('disabled') : undefined
}

async function montarConRol(rol) {
  const auth = useAuthStore()
  auth.usuario = { username: rol, rol }

  const wrapper = mount(IncidenciasGuardiaDialog, {
    props: {
      modelValue: true,
      guardia: { id: 1, fecha: fechaAyer(), estado: 'finalizada' },
      modo: 'cuadro',
    },
    global: { stubs },
    attachTo: document.body,
  })
  await flushPromises()
  return wrapper
}

describe('permiso para registrar incidencias fuera de fecha', () => {
  beforeEach(() => {
    document.body.innerHTML = ''
    vi.clearAllMocks()
    incidenciasMock.mockResolvedValue({ data: { items: [] } })
    setActivePinia(createPinia())
  })

  it('un administrador sí puede registrar en el día posterior', async () => {
    await montarConRol('admin')
    expect(registrarHabilitado()).toBe(true)
  })

  it('un cuadro no puede registrar en el día posterior', async () => {
    await montarConRol('cuadro')
    expect(registrarHabilitado()).toBe(false)
  })
})
