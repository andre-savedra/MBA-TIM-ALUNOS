import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import PrimeVue from 'primevue/config'
import ToastService from 'primevue/toastservice'

import ProductionDataView from '@/views/ProductionDataView.vue'

vi.mock('@/api/telemetry', () => ({
  listSources: vi.fn(),
  createSource: vi.fn(),
  latest: vi.fn(),
  messages: vi.fn(),
  series: vi.fn(),
}))

vi.mock('@/api/inventory', () => ({
  searchAssets: vi.fn(async () => []),
}))

vi.mock('vue-chartjs', () => ({
  Line: { name: 'Line', template: '<div class="chart-stub" />' },
}))

import { latest, listSources, messages, series } from '@/api/telemetry'

const connected = {
  id: 1,
  asset: 'asset-1',
  asset_name: 'Compressor principal',
  asset_code: 'AT-1000',
  line_name: 'Linha de Montagem',
  plant_unit_name: 'Unidade Fabril 1',
  topic: 'cmms/uf1/usi/lm1/at-1000',
  variables: ['temperatura', 'vibracao'],
  is_active: true,
  offline_after_seconds: 300,
  last_message_at: '2026-11-28T10:00:00-03:00',
  is_offline: false,
  communication_status: 'conectado',
  created_at: '2026-11-01T10:00:00-03:00',
}

const disconnected = {
  ...connected,
  id: 2,
  asset: 'asset-2',
  asset_name: 'Esteira de embalagem',
  asset_code: 'AT-2000',
  topic: 'cmms/uf1/usi/le1/at-2000',
  is_offline: true,
  communication_status: 'sem_comunicacao',
  last_message_at: null,
}

function mountView() {
  return mount(ProductionDataView, {
    global: {
      plugins: [PrimeVue, ToastService, createPinia()],
      stubs: { Line: { template: '<div class="chart-stub" />' } },
    },
  })
}

describe('ProductionDataView', () => {
  it('lista ativos conectados e sinaliza os sem comunicação', async () => {
    vi.mocked(listSources).mockResolvedValue({ count: 2, results: [connected, disconnected] })
    vi.mocked(latest).mockResolvedValue({
      source: connected,
      latest_payload: { temperatura: 63.2, vibracao: 2.4 },
      messages: [],
      server_time: '2026-11-28T10:05:00-03:00',
    })
    vi.mocked(series).mockResolvedValue({
      variable: 'temperatura',
      numeric_variables: ['temperatura', 'vibracao'],
      points: [
        { timestamp: '2026-11-28T10:00:00-03:00', value: 62.5 },
        { timestamp: '2026-11-28T10:05:00-03:00', value: 63.2 },
      ],
    })
    vi.mocked(messages).mockResolvedValue({
      count: 0,
      results: [],
      range: { start: null, end: null },
    })

    const wrapper = mountView()
    await flushPromises()

    const text = wrapper.text()
    expect(text).toContain('AT-1000')
    expect(text).toContain('conectado')
    expect(text).toContain('sem comunicação')
    expect(text).toContain('temperatura')
  })

  it('exibe o payload em JSON do ativo selecionado', async () => {
    vi.mocked(listSources).mockResolvedValue({ count: 1, results: [connected] })
    vi.mocked(latest).mockResolvedValue({
      source: connected,
      latest_payload: { temperatura: 70.1, origem: { gateway: 'gw-01' } },
      messages: [],
      server_time: '2026-11-28T10:05:00-03:00',
    })
    vi.mocked(series).mockResolvedValue({
      variable: 'temperatura',
      numeric_variables: ['temperatura'],
      points: [],
    })

    const wrapper = mountView()
    await flushPromises()

    expect(wrapper.get('pre.json-viewer').text()).toContain('70.1')
    expect(wrapper.get('pre.json-viewer').text()).toContain('gw-01')
  })
})
