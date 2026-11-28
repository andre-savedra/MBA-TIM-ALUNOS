import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import PrimeVue from 'primevue/config'
import ToastService from 'primevue/toastservice'

import AdminMqttPanel from '@/components/admin/AdminMqttPanel.vue'
import ToggleSwitch from 'primevue/toggleswitch'

vi.mock('@/api/admin', () => ({
  getMqttSettings: vi.fn(),
  updateMqttSettings: vi.fn(),
}))

import { getMqttSettings, updateMqttSettings } from '@/api/admin'

const settings = {
  enabled: false,
  broker_url: '',
  username: '',
  has_password: false,
  topic_filter: '#',
  qos: 0,
  connection_status: 'desabilitado' as const,
  last_error: '',
  last_connected_at: null,
  last_message_at: null,
  updated_at: '2026-11-28T10:00:00-03:00',
}

function mountPanel() {
  return mount(AdminMqttPanel, {
    global: { plugins: [PrimeVue, ToastService] },
  })
}

describe('AdminMqttPanel', () => {
  it('mostra a situação atual da conexão', async () => {
    vi.mocked(getMqttSettings).mockResolvedValue({
      ...settings,
      enabled: true,
      broker_url: 'ws://20.25.177.183:80/mqtt',
      connection_status: 'conectado',
      last_connected_at: '2026-11-28T10:00:00-03:00',
    })

    const wrapper = mountPanel()
    await flushPromises()

    expect(wrapper.text()).toContain('Conectado')
    const urlInput = wrapper.get('#mqtt-url').element as HTMLInputElement
    expect(urlInput.value).toBe('ws://20.25.177.183:80/mqtt')
  })

  it('não salva quando habilitado sem URL do broker', async () => {
    vi.mocked(getMqttSettings).mockResolvedValue(settings)

    const wrapper = mountPanel()
    await flushPromises()

    const toggle = wrapper.findComponent(ToggleSwitch)
    await toggle.vm.$emit('update:modelValue', true)
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('Informe a URL do broker')
    expect(updateMqttSettings).not.toHaveBeenCalled()
  })

  it('salva a URL do WebSocket e a senha digitada', async () => {
    vi.mocked(getMqttSettings).mockResolvedValue(settings)
    vi.mocked(updateMqttSettings).mockResolvedValue({
      ...settings,
      enabled: true,
      broker_url: 'ws://20.25.177.183:80/mqtt',
      has_password: true,
      connection_status: 'conectando',
    })

    const wrapper = mountPanel()
    await flushPromises()

    const toggle = wrapper.findComponent(ToggleSwitch)
    await toggle.vm.$emit('update:modelValue', true)
    await wrapper.get('#mqtt-url').setValue('ws://20.25.177.183:80/mqtt')
    await wrapper.get('#mqtt-password').setValue('segredo')
    await wrapper.get('#mqtt-filter').setValue('cmms/#')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(updateMqttSettings).toHaveBeenCalledWith(
      expect.objectContaining({
        enabled: true,
        broker_url: 'ws://20.25.177.183:80/mqtt',
        password: 'segredo',
        topic_filter: 'cmms/#',
      }),
    )
    expect(wrapper.text()).toContain('Configuração salva')
  })
})
