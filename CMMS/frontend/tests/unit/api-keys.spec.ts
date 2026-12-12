import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'

import AdminApiKeysView from '@/views/AdminApiKeysView.vue'
import { mountView } from '../helpers'
import { DialogStub, MultiSelectStub, SelectStub } from '../stubs'

const mocks = vi.hoisted(() => ({
  listApiKeys: vi.fn(),
  listScopes: vi.fn(),
  createApiKey: vi.fn(),
  revokeApiKey: vi.fn(),
  listUsers: vi.fn(),
}))

vi.mock('@/api/apiKeys', () => ({
  listApiKeys: () => mocks.listApiKeys(),
  listScopes: () => mocks.listScopes(),
  createApiKey: (...args: unknown[]) => mocks.createApiKey(...args),
  revokeApiKey: (...args: unknown[]) => mocks.revokeApiKey(...args),
}))

vi.mock('@/api/users', () => ({
  listUsers: () => mocks.listUsers(),
}))

const key = {
  id: 'key-1',
  name: 'Integração ERP',
  prefix: 'abc12345',
  suffix: 'wxyz',
  masked_key: 'abc12345••••wxyz',
  scopes: ['orders:read'],
  service_user: 'u1',
  service_user_email: 'servico@cmms.local',
  expires_at: null,
  revoked: false,
  expired: false,
  last_used_at: null,
  created_at: '2026-01-01T10:00:00-03:00',
}

describe('Administração de chaves de API', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.listApiKeys.mockResolvedValue({ count: 1, results: [key] })
    mocks.listScopes.mockResolvedValue([
      { value: 'orders:read', label: 'Consultar ordens' },
      { value: 'inventory:read', label: 'Consultar inventário' },
    ])
    mocks.listUsers.mockResolvedValue({
      count: 1,
      results: [
        {
          id: 'u1',
          email: 'servico@cmms.local',
          first_name: 'Serviço',
          last_name: 'IA',
          display_name: 'Serviço IA',
          role: 'analista_manutencao',
          is_active: true,
          is_service_account: true,
        },
      ],
    })
    mocks.createApiKey.mockResolvedValue({ ...key, id: 'key-2', key: 'segredo-unico-123' })
  })

  it('lista apenas a versão mascarada da chave', async () => {
    const { wrapper } = await mountView(AdminApiKeysView, {
      stubs: { Select: SelectStub, MultiSelect: MultiSelectStub, Dialog: DialogStub },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('abc12345••••wxyz')
    expect(wrapper.text()).toContain('Integração ERP')
    expect(wrapper.text()).not.toContain('segredo-unico-123')
  })

  it('mostra o valor completo uma única vez após a criação', async () => {
    const { wrapper } = await mountView(AdminApiKeysView, {
      stubs: { Select: SelectStub, MultiSelect: MultiSelectStub, Dialog: DialogStub },
    })
    await flushPromises()

    await wrapper.find('[data-test="new-key"]').trigger('click')
    await wrapper.find('#key-name').setValue('Nova integração')
    const selects = wrapper.findAllComponents(SelectStub)
    selects[0].vm.$emit('update:modelValue', 'u1')
    const multi = wrapper.findComponent(MultiSelectStub)
    multi.vm.$emit('update:modelValue', ['orders:read'])
    await flushPromises()

    const submit = wrapper
      .findAll('button')
      .find((button) => button.text().includes('Emitir chave'))
    expect(submit).toBeTruthy()
    await submit?.trigger('click')
    await flushPromises()

    expect(mocks.createApiKey).toHaveBeenCalledWith(
      expect.objectContaining({
        name: 'Nova integração',
        service_user: 'u1',
        scopes: ['orders:read'],
      }),
    )
    expect(wrapper.find('[data-test="raw-key"]').text()).toBe('segredo-unico-123')
  })
})
