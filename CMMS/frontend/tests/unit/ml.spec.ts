import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import MlView from '@/views/MlView.vue'
import { mountView } from '../helpers'
import { ChartStub, SelectStub } from '../stubs'

const mocks = vi.hoisted(() => ({
  fetchSourcesGrouped: vi.fn(),
  fetchSourceDataset: vi.fn(),
  importDataset: vi.fn(),
  trainModel: vi.fn(),
  listModels: vi.fn(),
  fetchModel: vi.fn(),
  fetchModelEvents: vi.fn(),
  deployModel: vi.fn(),
  downloadEdgePackage: vi.fn(),
}))

vi.mock('@/api/telemetry', () => ({ fetchSourcesGrouped: () => mocks.fetchSourcesGrouped() }))
vi.mock('@/api/ml', () => ({
  fetchSourceDataset: (...a: unknown[]) => mocks.fetchSourceDataset(...a),
  importDataset: (...a: unknown[]) => mocks.importDataset(...a),
  trainModel: (...a: unknown[]) => mocks.trainModel(...a),
  listModels: (...a: unknown[]) => mocks.listModels(...a),
  fetchModel: (...a: unknown[]) => mocks.fetchModel(...a),
  fetchModelEvents: (...a: unknown[]) => mocks.fetchModelEvents(...a),
  deployModel: (...a: unknown[]) => mocks.deployModel(...a),
  downloadEdgePackage: (...a: unknown[]) => mocks.downloadEdgePackage(...a),
}))

const source = {
  id: 'source-1',
  asset: 'asset-1',
  asset_name: 'Compressor',
  asset_code: 'CMP',
  asset_path: '/',
  line_name: 'L1',
  plant_unit_name: 'U1',
  topic: 'senai/tim2026/professor/medicoes/abc',
  expected_variables: [],
  inactivity_limit_minutes: 30,
  is_active: true,
  description: '',
  last_message_at: null,
  connected: true,
  created_at: '',
}

const T = 'data[].data.surfaceTemperature'
const V = 'data[].data.velX'
const readings = Array.from({ length: 30 }, (_, i) => ({
  t: new Date(Date.UTC(2026, 11, 12, 9, i)).toISOString(),
  v: { [T]: 45 + (i % 3), [V]: 2, 'data[].data.speed': 1770 },
}))

const trained = {
  id: 'model-1',
  name: 'Detector Compressor',
  asset: 'asset-1',
  asset_name: 'Compressor',
  source: 'source-1',
  source_topic: source.topic,
  data_origin: 'historico',
  variables: [T, V],
  params: { method: 'rms-z-v1', threshold: 2.61, variables: [] },
  metrics: {
    readings: 30,
    normal_readings: 29,
    marked_failures: 1,
    detected_failures: 1,
    recall: 1,
    false_alarms: 0,
    false_alarm_rate: 0,
    threshold: 2.61,
    threshold_basis: 'escolhido para separar as falhas marcadas do comportamento normal',
    persistence: 3,
    historical_orders: 0,
    dropped_variables: [],
    warning: '',
    period: null,
  },
  failure_marks: [],
  persistence: 3,
  max_gap_minutes: 30,
  deployment: 'none',
  deployment_display: 'Não implantado',
  edge_broker_url: 'mqtt://127.0.0.1:1883',
  edge_topic: source.topic,
  edge_last_seen_at: null,
  edge_status: {},
  edge_online: false,
  last_score: null,
  last_status: '',
  last_reading_at: null,
  consecutive: 0,
  readings_evaluated: 0,
  orders_opened: 0,
  created_at: '',
  scores: readings.map((row, i) => ({ t: row.t, score: i === 10 ? 3.2 : 0.5, anomaly: i === 10, marked: i === 10 })),
}

async function settle(): Promise<void> {
  for (let i = 0; i < 8; i += 1) {
    await vi.advanceTimersByTimeAsync(0)
    await Promise.resolve()
  }
}

describe('Machine Learning', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    mocks.fetchSourcesGrouped.mockResolvedValue({
      connected: [source],
      disconnected: [],
      assets_without_source: [],
      counts: { connected: 1, disconnected: 0, without_source: 0 },
    })
    mocks.listModels.mockResolvedValue([])
    mocks.fetchSourceDataset.mockResolvedValue({
      readings,
      count: readings.length,
      variables: [
        { name: T, group: 'data[].data', label: 'surfaceTemperature', count: 30 },
        { name: V, group: 'data[].data', label: 'velX', count: 30 },
        { name: 'data[].data.speed', group: 'data[].data', label: 'speed', count: 30 },
      ],
    })
    mocks.trainModel.mockResolvedValue(trained)
    mocks.deployModel.mockImplementation((_id: string, body: { deployment: string }) =>
      Promise.resolve({ ...trained, deployment: body.deployment, deployment_display: body.deployment }),
    )
    mocks.fetchModel.mockResolvedValue(trained)
    mocks.fetchModelEvents.mockResolvedValue([])
    mocks.downloadEdgePackage.mockResolvedValue(undefined)
  })

  afterEach(() => vi.useRealTimers())

  async function mountReady() {
    const mounted = await mountView(MlView, {
      stubs: { Chart: ChartStub, Select: SelectStub },
      route: '/production/ml?source=source-1',
    })
    await settle()
    await mounted.wrapper.find('[data-test="load-history"]').trigger('click')
    await settle()
    return mounted
  }

  it('carrega o histórico, marca falha e treina só com as variáveis escolhidas', async () => {
    const { wrapper } = await mountReady()
    expect(wrapper.text()).toContain('30 leituras')
    expect(wrapper.text()).toContain('data[ ] › data')

    const vm = wrapper.vm as unknown as { toggleMark: (i: number) => void; selectedVars: string[] }
    expect(vm.selectedVars).toEqual([T, V])
    vm.toggleMark(10)
    await settle()
    expect(wrapper.text()).toContain('1 leitura(s) marcada(s)')

    await wrapper.find('[data-test="train"]').trigger('click')
    await settle()
    const body = mocks.trainModel.mock.calls[0][0]
    expect(body.variables).toEqual([T, V])
    expect(body.failures).toEqual([readings[10].t])
    expect(Object.keys(body.readings[0].v)).toEqual([T, V])
    expect(body.asset).toBe('asset-1')
    expect(wrapper.find('[data-test="metrics"]').text()).toContain('1/1')
    expect(wrapper.find('[data-test="score-chart"]').exists()).toBe(true)
  })

  it('ativa em background e baixa o pacote edge', async () => {
    const { wrapper } = await mountReady()
    await wrapper.find('[data-test="train"]').trigger('click')
    await settle()

    await wrapper.find('[data-test="deploy-background"]').trigger('click')
    await settle()
    expect(mocks.deployModel).toHaveBeenCalledWith('model-1', expect.objectContaining({ deployment: 'background' }))
    expect(wrapper.find('[data-test="status-panel"]').exists()).toBe(true)

    await wrapper.find('[data-test="target-edge"]').setValue(true)
    await settle()
    await wrapper.find('[data-test="download-edge"]').trigger('click')
    await settle()
    expect(mocks.deployModel).toHaveBeenLastCalledWith(
      'model-1',
      expect.objectContaining({ deployment: 'edge', edge_topic: source.topic, edge_broker_url: 'mqtt://127.0.0.1:1883' }),
    )
    expect(mocks.downloadEdgePackage).toHaveBeenCalledWith('model-1', 'windows')
  })

  it('operador vê o aviso e não consegue treinar', async () => {
    const { wrapper } = await mountView(MlView, {
      stubs: { Chart: ChartStub, Select: SelectStub },
      route: '/production/ml?source=source-1',
      role: 'operador',
    })
    await settle()
    expect(wrapper.text()).toContain('treinar e implantar exigem')
    await wrapper.find('[data-test="load-history"]').trigger('click')
    await settle()
    expect(wrapper.find('[data-test="train"]').attributes('disabled')).toBeDefined()
  })
})

describe('Machine Learning sem ativos conectados', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    mocks.fetchSourcesGrouped.mockResolvedValue({
      connected: [],
      disconnected: [],
      assets_without_source: [],
      counts: { connected: 0, disconnected: 0, without_source: 0 },
    })
    mocks.listModels.mockResolvedValue([])
  })
  afterEach(() => vi.useRealTimers())

  it('explica que é preciso um ativo com MQTT antes de treinar', async () => {
    const { wrapper } = await mountView(MlView, { stubs: { Chart: ChartStub, Select: SelectStub } })
    await settle()
    expect(wrapper.find('[data-test="no-sources"]').text()).toContain('Nenhum ativo com conexão MQTT')
  })
})
