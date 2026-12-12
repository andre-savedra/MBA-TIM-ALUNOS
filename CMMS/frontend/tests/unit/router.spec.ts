import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

import router from '@/router'
import { useAuthStore } from '@/stores/auth'
import { testUser } from '../helpers'

const mocks = vi.hoisted(() => ({
  refreshAccessToken: vi.fn(),
  clearAccessToken: vi.fn(),
}))

vi.mock('@/api/http', () => ({
  refreshAccessToken: () => mocks.refreshAccessToken(),
  clearAccessToken: () => mocks.clearAccessToken(),
}))

describe('guarda de rotas', () => {
  beforeEach(async () => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    await router.push('/login')
  })

  it('redireciona usuário não autenticado para o login', async () => {
    mocks.refreshAccessToken.mockRejectedValue(new Error('sem sessão'))

    await router.push('/inventory')

    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.redirect).toBe('/inventory')
  })

  it('permite rota autorizada para o perfil', async () => {
    mocks.refreshAccessToken.mockRejectedValue(new Error('sem sessão'))
    const auth = useAuthStore()
    auth.applySession(testUser('operador'), [
      'inventory.view',
      'orders.view',
      'orders.create',
      'dashboard.view',
    ])
    auth.ready = true

    await router.push('/inventory')

    expect(router.currentRoute.value.name).toBe('inventory')
  })

  it('bloqueia rota administrativa para perfil sem permissão', async () => {
    mocks.refreshAccessToken.mockRejectedValue(new Error('sem sessão'))
    const auth = useAuthStore()
    auth.applySession(testUser('operador'), ['dashboard.view', 'inventory.view'])
    auth.ready = true

    await router.push('/admin/users')

    expect(router.currentRoute.value.name).toBe('forbidden')
  })

  it('permite rota administrativa para admin', async () => {
    mocks.refreshAccessToken.mockRejectedValue(new Error('sem sessão'))
    const auth = useAuthStore()
    auth.applySession(testUser('admin'), ['admin.users', 'dashboard.view'])
    auth.ready = true

    await router.push('/admin/users')

    expect(router.currentRoute.value.name).toBe('admin-users')
  })
})
