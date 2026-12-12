import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'

import AdminMqttView from '@/views/AdminMqttView.vue'
import { mountView } from '../helpers'
import { SelectStub, ToggleSwitchStub } from '../stubs'

const mocks = vi.hoisted(() => ({
  getMqttSettings: vi.fn(),
  updateMqttSettings: vi.fn(),
  testMqttConnection: vi.fn(),
}))

vi.mock('@/api/integrations', () => ({
  getMqttSettings: () => mocks.getMqttSettings(),
  updateMqttSettings: (...args: unknown[]) => mocks.updateMqttSettings(...args),
  testMqttConnection: () => mocks.testMqttConnection(),
}))

const settings = {
  enabled: true,
  url: 'ws://broker.exemplo:80/mqtt',
  username: 'usuario',
  has_password: true,
  client_id: 'cmms-senai-web',
  keepalive: 60,
  qos: 0,
  extra_topics: ['fabrica/+/status'],
  verify_tls: true,
  is_connected: true,
  last_connected_at: '2026-11-28T10:00:00-03:00',
  last_disconnected_at: null,
  last_error: '',
  last_message_at: '2026-11-28T10:01:00-03:00',
  active_sources: 2,
  subscribed_topics: ['senai/linha/ativo', 'fabrica/+/status'],
  updated_at: '2026-11-28T10:00:00-03:00',
  worker_running: true,
  source_count: 2,
}

describe('Administração do broker MQTT', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.getMqttSettings.mockResolvedValue(settings)
    mocks.updateMqttSettings.mockImplementation((payload) =>
      Promise.resolve({ ...settings, ...payload }),
    )
    mocks.testMqttConnection.mockResolvedValue({
      detail: 'Conexão solicitada. Acompanhe o status abaixo.',
      worker_running: true,
    })
  })

  it('mostra URL, status, tópicos e nunca expõe a senha', async () => {
    const { wrapper } = await mountView(AdminMqttView, {
      stubs: { Select: SelectStub, ToggleSwitch: ToggleSwitchStub },
    })
    await flushPromises()

    const text = wrapper.text()
    expect((wrapper.find('#mqtt-url').element as HTMLInputElement).value).toBe(
      'ws://broker.exemplo:80/mqtt',
    )
    expect(text).toContain('Conectado')
    expect(text).toContain('senai/linha/ativo')
    expect(text).toContain('fabrica/+/status')
    expect(text).not.toContain('senha-de-teste')
    wrapper.unmount()
  })

  it('salva a configuração sem reenviar a senha em branco', async () => {
    const { wrapper } = await mountView(AdminMqttView, {
      stubs: { Select: SelectStub, ToggleSwitch: ToggleSwitchStub },
    })
    await flushPromises()

    await wrapper.find('[data-test="mqtt-save"]').trigger('click')
    await flushPromises()

    expect(mocks.updateMqttSettings).toHaveBeenCalled()
    const payload = mocks.updateMqttSettings.mock.calls[0][0]
    expect(payload).toMatchObject({
      enabled: true,
      url: 'ws://broker.exemplo:80/mqtt',
      username: 'usuario',
      extra_topics: ['fabrica/+/status'],
    })
    expect(payload.password).toBeUndefined()
    wrapper.unmount()
  })

  it('solicita o teste de conexão', async () => {
    const { wrapper } = await mountView(AdminMqttView, {
      stubs: { Select: SelectStub, ToggleSwitch: ToggleSwitchStub },
    })
    await flushPromises()

    const testButton = wrapper
      .findAll('button')
      .find((button) => button.text().includes('Testar conexão'))
    await testButton?.trigger('click')
    await flushPromises()

    expect(mocks.testMqttConnection).toHaveBeenCalled()
    wrapper.unmount()
  })
})
