import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'
import { defineComponent } from 'vue'

import MonitoringView from '@/views/MonitoringView.vue'
import { mountView } from '../helpers'
import { MultiSelectStub, SelectStub, ToggleSwitchStub } from '../stubs'

const mocks = vi.hoisted(() => ({
  fetchSourcesGrouped: vi.fn(),
  fetchLatest: vi.fn(),
  fetchVariables: vi.fn(),
  fetchSeries: vi.fn(),
  listSourcesForAsset: vi.fn(),
  createTelemetrySource: vi.fn(),
  updateTelemetrySource: vi.fn(),
  getMqttStatus: vi.fn(),
}))

vi.mock('@/api/telemetry', () => ({
  fetchSourcesGrouped: () => mocks.fetchSourcesGrouped(),
  fetchLatest: (...args: unknown[]) => mocks.fetchLatest(...args),
  fetchVariables: (...args: unknown[]) => mocks.fetchVariables(...args),
  fetchSeries: (...args: unknown[]) => mocks.fetchSeries(...args),
  listSourcesForAsset: (...args: unknown[]) => mocks.listSourcesForAsset(...args),
  createTelemetrySource: (...args: unknown[]) => mocks.createTelemetrySource(...args),
  updateTelemetrySource: (...args: unknown[]) => mocks.updateTelemetrySource(...args),
}))

vi.mock('@/api/integrations', () => ({
  getMqttStatus: () => mocks.getMqttStatus(),
}))

const SignalChartStub = defineComponent({
  name: 'SignalChart',
  props: ['series', 'height'],
  template: '<div class="signal-chart-stub" />',
})

const source = {
  id: 'source-1',
  asset: 'asset-1',
  asset_name: 'Torno CNC 01',
  asset_code: 'PAT-1001',
  asset_path: '/u/l/a/',
  line_name: 'Linha CNC',
  plant_unit_name: 'Unidade SENAI',
  topic: 'senai/linha-cnc/torno-01',
  expected_variables: ['temperatura', 'motor.rpm'],
  inactivity_limit_minutes: 30,
  is_active: true,
  description: '',
  last_message_at: new Date().toISOString(),
  connected: true,
  created_at: new Date().toISOString(),
}

const broker = {
  enabled: true,
  url: 'ws://broker.exemplo:80/mqtt',
  username: 'usuario',
  has_password: true,
  client_id: 'cmms-senai-web',
  keepalive: 60,
  qos: 0,
  extra_topics: [],
  verify_tls: true,
  is_connected: true,
  last_connected_at: new Date().toISOString(),
  last_disconnected_at: null,
  last_error: '',
  last_message_at: new Date().toISOString(),
  active_sources: 1,
  subscribed_topics: ['senai/linha-cnc/torno-01'],
  updated_at: new Date().toISOString(),
  worker_running: true,
  source_count: 1,
}

describe('Monitoramento MQTT', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.getMqttStatus.mockResolvedValue(broker)
    mocks.fetchSourcesGrouped.mockResolvedValue({
      connected: [source],
      disconnected: [],
      assets_without_source: [],
      counts: { connected: 1, disconnected: 0, without_source: 0 },
    })
    mocks.fetchLatest.mockResolvedValue({
      source: 'source-1',
      asset: 'Torno CNC 01',
      connected: true,
      last_received_at: new Date().toISOString(),
      has_recent_data: true,
      messages: [],
      latest_payload: { temperatura: 71.5, motor: { rpm: 1750 }, estado: 'ligado' },
      count: 1,
    })
    mocks.fetchVariables.mockResolvedValue({
      variables: [
        { name: 'temperatura', numeric: true, count: 10 },
        { name: 'motor.rpm', numeric: true, count: 10 },
        { name: 'estado', numeric: false, count: 10 },
      ],
    })
    mocks.fetchSeries.mockImplementation((_id: string, variable: string) =>
      Promise.resolve({
        variable,
        numeric: true,
        points: [
          { timestamp: '2026-11-28T10:00:00-03:00', value: 70 },
          { timestamp: '2026-11-28T10:05:00-03:00', value: null },
          { timestamp: '2026-11-28T10:10:00-03:00', value: 72 },
        ],
        gaps: 1,
      }),
    )
    mocks.listSourcesForAsset.mockResolvedValue([source])
  })

  it('mostra status do broker, ativos e últimos sinais', async () => {
    const { wrapper } = await mountView(MonitoringView, {
      stubs: {
        SignalChart: SignalChartStub,
        Select: SelectStub,
        MultiSelect: MultiSelectStub,
        ToggleSwitch: ToggleSwitchStub,
      },
    })
    await flushPromises()
    await flushPromises()

    const text = wrapper.text()
    expect(text).toContain('ws://broker.exemplo:80/mqtt')
    expect(text).toContain('Conectado')
    expect(text).toContain('Torno CNC 01')
    expect(text).toContain('temperatura')
    expect(text).toContain('71.50')
    expect(text).toContain('motor.rpm')
    expect(text).toContain('1750')

    const chart = wrapper.findComponent(SignalChartStub)
    expect(chart.exists()).toBe(true)
    expect(chart.props('series')).toHaveLength(1)
    expect(chart.props('series')[0].gaps).toBe(1)
    wrapper.unmount()
  })

  it('pausa a atualização automática', async () => {
    const { wrapper } = await mountView(MonitoringView, {
      stubs: {
        SignalChart: SignalChartStub,
        Select: SelectStub,
        MultiSelect: MultiSelectStub,
        ToggleSwitch: ToggleSwitchStub,
      },
    })
    await flushPromises()

    await wrapper.find('[data-test="monitoring-pause"]').trigger('click')
    expect(wrapper.text()).toContain('Atualização pausada')
    wrapper.unmount()
  })

  it('exibe estado vazio quando o broker está desabilitado', async () => {
    mocks.getMqttStatus.mockResolvedValue({
      ...broker,
      enabled: false,
      is_connected: false,
      url: '',
      subscribed_topics: [],
      active_sources: 0,
    })
    const { wrapper } = await mountView(MonitoringView, {
      stubs: {
        SignalChart: SignalChartStub,
        Select: SelectStub,
        MultiSelect: MultiSelectStub,
        ToggleSwitch: ToggleSwitchStub,
      },
    })
    await flushPromises()

    expect(wrapper.text()).toContain('O broker está desabilitado')
    wrapper.unmount()
  })
})
