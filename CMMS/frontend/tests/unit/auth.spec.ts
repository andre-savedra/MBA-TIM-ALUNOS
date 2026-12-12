import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

import { useAuthStore } from '@/stores/auth'
const mocks = vi.hoisted(() => ({
  login: vi.fn(),
  fetchMe: vi.fn(),
  logoutRequest: vi.fn(),
  refreshAccessToken: vi.fn(),
  clearAccessToken: vi.fn(),
}))

vi.mock('@/api/auth', () => ({
  login: (...args: unknown[]) => mocks.login(...args),
  fetchMe: () => mocks.fetchMe(),
  logoutRequest: () => mocks.logoutRequest(),
}))

vi.mock('@/api/http', () => ({
  refreshAccessToken: () => mocks.refreshAccessToken(),
  clearAccessToken: () => mocks.clearAccessToken(),
}))

describe('store de autenticação', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    mocks.clearAccessToken()
  })

  it('faz login e expõe as permissões do perfil', async () => {
    mocks.login.mockResolvedValue({
      access: 'access',
      refresh: 'refresh',
      user: {
        id: '1',
        email: 'a@b.com',
        first_name: 'Ana',
        last_name: 'Silva',
        display_name: 'Ana Silva',
        role: 'analista_manutencao',
        is_active: true,
      },
      permissions: ['orders.view', 'orders.assign'],
    })
    const auth = useAuthStore()

    await auth.login('a@b.com', 'senha')

    expect(auth.isAuthenticated).toBe(true)
    expect(auth.can('orders.assign')).toBe(true)
    expect(auth.can('admin.users')).toBe(false)
    expect(auth.role).toBe('analista_manutencao')
  })

  it('restaura a sessão a partir do refresh cookie', async () => {
    mocks.refreshAccessToken.mockResolvedValue('novo-access')
    mocks.fetchMe.mockResolvedValue({
      id: '2',
      email: 'op@b.com',
      first_name: 'O',
      last_name: 'P',
      display_name: 'Operador',
      role: 'operador',
      is_active: true,
      permissions: ['orders.create'],
    })
    const auth = useAuthStore()

    await auth.restore()

    expect(auth.isAuthenticated).toBe(true)
    expect(auth.can('orders.create')).toBe(true)
    expect(auth.ready).toBe(true)
  })

  it('permanece anônimo quando não há refresh válido', async () => {
    mocks.refreshAccessToken.mockRejectedValue(new Error('sem cookie'))
    const auth = useAuthStore()

    await auth.restore()

    expect(auth.isAuthenticated).toBe(false)
    expect(auth.ready).toBe(true)
  })

  it('logout limpa a sessão local mesmo com falha de rede', async () => {
    mocks.logoutRequest.mockRejectedValue(new Error('offline'))
    const auth = useAuthStore()
    auth.applySession(
      {
        id: '1',
        email: 'a@b.com',
        first_name: 'A',
        last_name: 'B',
        display_name: 'A B',
        role: 'operador',
        is_active: true,
      },
      ['orders.view'],
    )

    await auth.logout()

    expect(auth.isAuthenticated).toBe(false)
    expect(auth.permissions).toEqual([])
  })
})
