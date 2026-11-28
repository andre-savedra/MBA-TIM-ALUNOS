import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

import { useAuthStore } from '@/stores/auth'
import { tokenStore } from '@/api/token'

vi.mock('@/api/auth', () => ({
  loginRequest: vi.fn(),
  refreshRequest: vi.fn(),
  logoutRequest: vi.fn(),
  meRequest: vi.fn(),
}))

import { loginRequest, logoutRequest, refreshRequest } from '@/api/auth'

const analyst = {
  id: 2,
  email: 'analista@cmms.test',
  first_name: 'Ana',
  last_name: 'Lista',
  full_name: 'Ana Lista',
  role: 'analista_manutencao' as const,
  is_active: true,
  capabilities: ['dashboard.view', 'orders.assign', 'inventory.manage'],
}

describe('store de autenticação', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    tokenStore.set(null)
  })

  it('guarda o token em memória e expõe capacidades após login', async () => {
    vi.mocked(loginRequest).mockResolvedValue({ access: 'token-1', user: analyst })

    const auth = useAuthStore()
    await auth.login('analista@cmms.test', 'senha')

    expect(tokenStore.get()).toBe('token-1')
    expect(auth.isAuthenticated).toBe(true)
    expect(auth.can('orders.assign')).toBe(true)
    expect(auth.can('admin.users')).toBe(false)
    expect(auth.isAdmin).toBe(false)
  })

  it('restaura a sessão pelo cookie de renovação', async () => {
    vi.mocked(refreshRequest).mockResolvedValue({ access: 'token-2', user: analyst })

    const auth = useAuthStore()
    const restored = await auth.restore()

    expect(restored).toBe(true)
    expect(auth.user?.email).toBe('analista@cmms.test')
  })

  it('limpa a sessão quando a renovação falha', async () => {
    vi.mocked(refreshRequest).mockRejectedValue(new Error('sem cookie'))

    const auth = useAuthStore()
    const restored = await auth.restore()

    expect(restored).toBe(false)
    expect(auth.isAuthenticated).toBe(false)
    expect(tokenStore.get()).toBeNull()
  })

  it('revoga a sessão no logout', async () => {
    vi.mocked(loginRequest).mockResolvedValue({ access: 'token-3', user: analyst })
    vi.mocked(logoutRequest).mockResolvedValue()

    const auth = useAuthStore()
    await auth.login('analista@cmms.test', 'senha')
    await auth.logout()

    expect(logoutRequest).toHaveBeenCalled()
    expect(auth.user).toBeNull()
    expect(tokenStore.get()).toBeNull()
  })
})
