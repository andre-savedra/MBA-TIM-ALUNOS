import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import PrimeVue from 'primevue/config'
import Checkbox from 'primevue/checkbox'
import Select from 'primevue/select'

vi.mock('@/api/admin', () => ({
  listUsers: vi.fn(),
  createUser: vi.fn(),
  updateUser: vi.fn(),
  deactivateUser: vi.fn(),
  activateUser: vi.fn(),
  setUserPassword: vi.fn(),
  listApiKeys: vi.fn(),
  createApiKey: vi.fn(),
  revokeApiKey: vi.fn(),
  listScopes: vi.fn(),
  getMcpSettings: vi.fn(),
  updateMcpSettings: vi.fn(),
  listMcpAudit: vi.fn(),
  listMcpTools: vi.fn(),
}))

vi.mock('@/api/powerbi', () => ({
  listReports: vi.fn(),
  createReport: vi.fn(),
  updateReport: vi.fn(),
  deleteReport: vi.fn(),
}))

import {
  createApiKey,
  getMcpSettings,
  listApiKeys,
  listMcpAudit,
  listMcpTools,
  listScopes,
  listUsers,
  revokeApiKey,
  updateMcpSettings,
} from '@/api/admin'
import type { ApiKeyCreated } from '@/api/admin'
import { listReports } from '@/api/powerbi'
import AdminApiKeysPanel from '@/components/admin/AdminApiKeysPanel.vue'
import AdminMcpPanel from '@/components/admin/AdminMcpPanel.vue'
import AdminPowerBiPanel from '@/components/admin/AdminPowerBiPanel.vue'
import AdminUsersPanel from '@/components/admin/AdminUsersPanel.vue'
import AdminView from '@/views/AdminView.vue'
import type { McpSettings, PowerBiReport, User } from '@/types/models'
import type { ApiKeyRecord } from '@/types/models'

const users: User[] = [
  {
    id: 1,
    email: 'admin@cmms.test',
    first_name: 'Ana',
    last_name: 'Administradora',
    full_name: 'Ana Administradora',
    role: 'admin',
    is_active: true,
    capabilities: ['admin.users'],
  },
  {
    id: 2,
    email: 'mecanico@cmms.test',
    first_name: 'Marcos',
    last_name: 'Mecânico',
    full_name: 'Marcos Mecânico',
    role: 'manutencao',
    is_active: false,
    capabilities: ['orders.view'],
  },
]

const apiKeyRecord: ApiKeyRecord = {
  id: 10,
  name: 'Integração ERP',
  prefix: 'cmms_ab12',
  scopes: ['orders.read'],
  service_user: 2,
  service_user_email: 'mecanico@cmms.test',
  expires_at: null,
  revoked_at: null,
  last_used_at: null,
  created_at: '2026-01-05T12:00:00Z',
  status: 'active',
}

const createdKey: ApiKeyCreated = {
  ...apiKeyRecord,
  id: 11,
  key: 'cmms_live_9f8e7d6c5b4a3210',
  warning: 'Guarde esta chave em local seguro. Ela não será exibida novamente.',
}

const reports: PowerBiReport[] = [
  {
    id: 1,
    name: 'Painel de Manutenção',
    workspace_id: 'ws-manutencao',
    report_id: 'rep-1',
    allowed_roles: ['admin', 'manutencao'],
    is_active: true,
  },
  {
    id: 2,
    name: 'Indicadores de Produção',
    workspace_id: 'ws-producao',
    report_id: 'rep-2',
    allowed_roles: [],
    is_active: false,
  },
]

const mcpSettings: McpSettings = {
  enabled: false,
  write_enabled: false,
  service_user: 2,
  service_user_name: 'Marcos Mecânico',
  service_user_email: 'mecanico@cmms.test',
  updated_at: '2026-01-05T12:00:00Z',
}

beforeEach(() => {
  vi.mocked(listUsers).mockResolvedValue({ count: users.length, results: users })
  vi.mocked(listApiKeys).mockResolvedValue({ count: 1, results: [apiKeyRecord] })
  vi.mocked(listScopes).mockResolvedValue([
    { value: 'orders.read', label: 'Ler ordens' },
    { value: 'orders.write', label: 'Escrever ordens' },
  ])
  vi.mocked(createApiKey).mockResolvedValue(createdKey)
  vi.mocked(revokeApiKey).mockResolvedValue({ ...apiKeyRecord, status: 'revoked' })
  vi.mocked(getMcpSettings).mockResolvedValue(mcpSettings)
  vi.mocked(updateMcpSettings).mockResolvedValue(mcpSettings)
  vi.mocked(listMcpTools).mockResolvedValue([
    { name: 'list_orders', description: 'Lista as ordens de manutenção.' },
  ])
  vi.mocked(listMcpAudit).mockResolvedValue({ count: 0, results: [] })
  vi.mocked(listReports).mockResolvedValue({ count: reports.length, results: reports })
})

afterEach(() => {
  document.body.innerHTML = ''
})

describe('visão de administração', () => {
  it('alterna entre os painéis pelas abas', async () => {
    const wrapper = mount(AdminView, { global: { plugins: [PrimeVue] } })
    await flushPromises()

    expect(wrapper.text()).toContain('Administração')
    expect(wrapper.text()).toContain('admin@cmms.test')

    const powerBiTab = wrapper.findAll('button').find((button) => button.text() === 'Power BI')
    expect(powerBiTab).toBeTruthy()

    await powerBiTab!.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Relatórios Power BI')
    expect(wrapper.text()).toContain('Painel de Manutenção')
    expect(listReports).toHaveBeenCalled()

    wrapper.unmount()
  })
})

describe('painel de administração de usuários', () => {
  it('renderiza os e-mails retornados pela API', async () => {
    const wrapper = mount(AdminUsersPanel, { global: { plugins: [PrimeVue] } })
    await flushPromises()

    expect(listUsers).toHaveBeenCalledTimes(1)
    expect(wrapper.text()).toContain('admin@cmms.test')
    expect(wrapper.text()).toContain('mecanico@cmms.test')
    expect(wrapper.text()).toContain('Administrador')
    expect(wrapper.text()).toContain('Manutenção')
    expect(wrapper.text()).toContain('Ativo')
    expect(wrapper.text()).toContain('Inativo')

    wrapper.unmount()
  })
})

describe('painel de administração de chaves de API', () => {
  it('exibe o valor da chave criada uma única vez', async () => {
    const wrapper = mount(AdminApiKeysPanel, { global: { plugins: [PrimeVue] } })
    await flushPromises()

    expect(wrapper.text()).toContain('Integração ERP')
    expect(wrapper.html()).not.toContain(createdKey.key)

    const createButton = wrapper
      .findAll('button')
      .find((button) => button.text().includes('Nova chave'))
    expect(createButton).toBeTruthy()

    await createButton!.trigger('click')
    await flushPromises()

    expect(wrapper.find('#api-key-name').exists()).toBe(true)
    await wrapper.find('#api-key-name').setValue('Integração ERP')

    const serviceUserSelect = wrapper.findComponent(Select)
    serviceUserSelect.vm.$emit('update:modelValue', users[1].id)
    await flushPromises()

    const scopeCheckboxes = wrapper.findAllComponents(Checkbox)
    expect(scopeCheckboxes.length).toBe(2)
    await scopeCheckboxes[0].find('input').setValue(true)
    await flushPromises()

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(createApiKey).toHaveBeenCalledTimes(1)
    expect(createApiKey).toHaveBeenCalledWith({
      name: 'Integração ERP',
      service_user: users[1].id,
      scopes: ['orders.read'],
      expires_at: null,
    })

    expect(wrapper.text()).toContain('Chave de API criada')
    expect(wrapper.text()).toContain('não será exibida novamente')

    const occurrences = wrapper.html().split(createdKey.key).length - 1
    expect(occurrences).toBe(1)

    wrapper.unmount()
  })

  it('revoga a chave de API após confirmação', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true)

    const wrapper = mount(AdminApiKeysPanel, { global: { plugins: [PrimeVue] } })
    await flushPromises()

    const revokeButton = wrapper
      .findAll('button')
      .find((button) => button.text().includes('Revogar'))
    expect(revokeButton).toBeTruthy()

    await revokeButton!.trigger('click')
    await flushPromises()

    expect(confirmSpy).toHaveBeenCalled()
    expect(revokeApiKey).toHaveBeenCalledWith(apiKeyRecord.id)

    confirmSpy.mockRestore()
    wrapper.unmount()
  })
})

describe('painel de administração do Power BI', () => {
  it('renderiza os nomes dos relatórios retornados pela API', async () => {
    const wrapper = mount(AdminPowerBiPanel, { global: { plugins: [PrimeVue] } })
    await flushPromises()

    expect(listReports).toHaveBeenCalledTimes(1)
    expect(wrapper.text()).toContain('Painel de Manutenção')
    expect(wrapper.text()).toContain('Indicadores de Produção')
    expect(wrapper.text()).toContain('Todos os perfis')

    wrapper.unmount()
  })
})

describe('painel de administração do servidor MCP', () => {
  it('não salva o servidor habilitado sem usuário de serviço', async () => {
    vi.mocked(getMcpSettings).mockResolvedValue({
      ...mcpSettings,
      enabled: true,
      service_user: null,
      service_user_name: null,
      service_user_email: null,
    })

    const wrapper = mount(AdminMcpPanel, { global: { plugins: [PrimeVue] } })
    await flushPromises()

    const saveButton = wrapper
      .findAll('button')
      .find((button) => button.text().includes('Salvar configuração'))
    expect(saveButton).toBeTruthy()

    await saveButton!.trigger('click')
    await flushPromises()

    expect(updateMcpSettings).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('Selecione um usuário de serviço')
    expect(wrapper.text()).toContain('list_orders')

    wrapper.unmount()
  })
})
