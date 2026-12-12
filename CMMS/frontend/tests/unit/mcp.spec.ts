import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'

import AdminMcpView from '@/views/AdminMcpView.vue'
import { mountView } from '../helpers'
import { SelectStub, ToggleSwitchStub } from '../stubs'

const mocks = vi.hoisted(() => ({
  getMcpSettings: vi.fn(),
  updateMcpSettings: vi.fn(),
  listMcpAudit: vi.fn(),
}))

vi.mock('@/api/integrations', () => ({
  getMcpSettings: () => mocks.getMcpSettings(),
  updateMcpSettings: (...args: unknown[]) => mocks.updateMcpSettings(...args),
  listMcpAudit: (...args: unknown[]) => mocks.listMcpAudit(...args),
}))

const settings = {
  enabled: true,
  write_enabled: false,
  service_user: 'u1',
  service_user_email: 'ia@cmms.local',
  service_user_name: 'IA CMMS',
  available_service_users: [
    {
      id: 'u1',
      email: 'ia@cmms.local',
      display_name: 'IA CMMS',
      role: 'analista_manutencao',
      is_service_account: true,
    },
  ],
  updated_at: '2026-01-01T10:00:00-03:00',
}

describe('Administração do servidor MCP', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.getMcpSettings.mockResolvedValue(settings)
    mocks.updateMcpSettings.mockImplementation((payload) =>
      Promise.resolve({ ...settings, ...payload }),
    )
    mocks.listMcpAudit.mockResolvedValue({
      count: 1,
      results: [
        {
          id: 'audit-1',
          tool: 'list_assets',
          params: { token: '***' },
          service_user_email: 'ia@cmms.local',
          result: 'success',
          detail: '',
          duration_ms: 12,
          created_at: '2026-01-01T10:05:00-03:00',
        },
      ],
    })
  })

  it('carrega configuração, endpoint e auditoria', async () => {
    const { wrapper } = await mountView(AdminMcpView, {
      stubs: { Select: SelectStub, ToggleSwitch: ToggleSwitchStub },
    })
    await flushPromises()

    const text = wrapper.text()
    expect(text).toContain('ia@cmms.local')
    expect(text).toContain('/mcp')
    expect(text).toContain('list_assets')
    expect(text).toContain('success')
  })

  it('salva os toggles e o usuário de serviço', async () => {
    const { wrapper } = await mountView(AdminMcpView, {
      stubs: { Select: SelectStub, ToggleSwitch: ToggleSwitchStub },
    })
    await flushPromises()

    const save = wrapper.findAll('button').find((button) => button.text().includes('Salvar configuração'))
    await save?.trigger('click')
    await flushPromises()

    expect(mocks.updateMcpSettings).toHaveBeenCalledWith({
      enabled: true,
      write_enabled: false,
      service_user: 'u1',
    })
  })

  it('exibe pendência quando não há usuário de serviço', async () => {
    mocks.getMcpSettings.mockResolvedValue({
      ...settings,
      enabled: false,
      service_user: null,
      available_service_users: [],
    })
    const { wrapper } = await mountView(AdminMcpView, {
      stubs: { Select: SelectStub, ToggleSwitch: ToggleSwitchStub },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('Crie um usuário de serviço')
  })
})
