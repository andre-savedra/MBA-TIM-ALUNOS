import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'

import MLTrainingView from '@/views/MLTrainingView.vue'
import type { MlDataset, MlDeployPayload, MlModel } from '@/api/ml'
import { mountView } from '../helpers'
import { ChartStub, SelectStub } from '../stubs'

const mocks = vi.hoisted(() => ({
  fetchSourcesGrouped: vi.fn(),
  fetchDataset: vi.fn(),
  importDataset: vi.fn(),
  createModel: vi.fn(),
  listModels: vi.fn(),
  getModel: vi.fn(),
  deleteModel: vi.fn(),
  deployModel: vi.fn(),
  downloadEdgePackage: vi.fn(),
  fetchEvents: vi.fn(),
}))

vi.mock('@/api/telemetry', () => ({
  fetchSourcesGrouped: () => mocks.fetchSourcesGrouped(),
}))

vi.mock('@/api/ml', () => ({
  fetchDataset: (...args: unknown[]) => mocks.fetchDataset(...args),
  importDataset: (...args: unknown[]) => mocks.importDataset(...args),
  createModel: (...args: unknown[]) => mocks.createModel(...args),
  listModels: (...args: unknown[]) => mocks.listModels(...args),
  getModel: (...args: unknown[]) => mocks.getModel(...args),
  deleteModel: (...args: unknown[]) => mocks.deleteModel(...args),
  deployModel: (...args: unknown[]) => mocks.deployModel(...args),
  downloadEdgePackage: (...args: unknown[]) => mocks.downloadEdgePackage(...args),
  fetchEvents: (...args: unknown[]) => mocks.fetchEvents(...args),
}))

const source = {
  id: 'source-1',
  asset: 'asset-1',
  asset_name: 'Compressor Principal',
  asset_code: 'CMP-1',
  asset_path: '/unidade/linha/compressor/',
  line_name: 'Linha 1',
  plant_unit_name: 'Unidade 1',
  topic: 'fabrica/linha1/compressor',
  expected_variables: ['temperature', 'vibration'],
  inactivity_limit_minutes: 30,
  is_active: true,
  description: '',
  last_message_at: '2026-01-01T10:00:00-03:00',
  connected: true,
  created_at: '2026-01-01T09:00:00-03:00',
}

const readings = Array.from({ length: 24 }, (_, index) => ({
  t: new Date(Date.UTC(2026, 0, 1, 10, index * 5)).toISOString(),
  v: {
    temperature: 60 + index,
    vibration: 2 + index * 0.1,
    pressure: 10 + (index % 3),
    state: 'ligado',
  },
}))

const dataset: MlDataset = {
  source: { id: 'source-1', topic: source.topic },
  asset: { id: 'asset-1', name: 'Compressor Principal', code: 'CMP-1' },
  readings,
  variables: [
    { name: 'temperature', label: 'Temperatura', group: 'Clima', numeric: true, count: 24 },
    { name: 'vibration', label: 'Vibração', group: 'Mecânica', numeric: true, count: 24 },
    { name: 'pressure', label: 'Pressão', group: 'Processo', numeric: true, count: 24 },
    { name: 'state', label: 'Estado', group: 'Processo', numeric: false, count: 24 },
  ],
  count: 24,
  range: { start: readings[0].t, end: readings[23].t },
}

const model: MlModel = {
  id: 'model-1',
  name: 'Detector Compressor Principal',
  asset: 'asset-1',
  asset_name: 'Compressor Principal',
  asset_code: 'CMP-1',
  source: 'source-1',
  source_topic: source.topic,
  origin: 'history',
  variables: ['temperature', 'vibration'],
  metrics: {
    readings: 24,
    normal: 23,
    failures_marked: 1,
    failures_detected: 1,
    false_alarms: 1,
    false_alarm_rate: 0.04,
    threshold: 2.5,
    reason: 'Limiar escolhido para separar as falhas marcadas.',
    discarded: [{ name: 'pressure', reason: 'variável constante' }],
    warning: 'Poucas falhas marcadas: valide o modelo com o time de manutenção.',
    period: { start: readings[0].t, end: readings[23].t },
    historical_orders: 1,
    scores: readings.map((reading, index) => ({
      t: reading.t,
      score: 1 + index * 0.1,
      anomaly: index === 3,
      marked: index === 2,
    })),
  },
  failures_marked: [readings[2].t],
  persistence: 3,
  max_gap_minutes: 30,
  deployment: 'none',
  edge: { broker_url: '', topic: '', api_key_prefix: null, last_contact_at: null, status: {} },
  runtime: {
    last_score: null,
    last_status: null,
    last_reading_at: null,
    consecutive: 0,
    evaluated: 0,
  },
  created_at: '2026-01-02T10:00:00-03:00',
  updated_at: '2026-01-02T10:00:00-03:00',
}

const emptyGrouped = {
  connected: [],
  disconnected: [],
  assets_without_source: [],
  counts: { connected: 0, disconnected: 0, without_source: 0 },
}

const grouped = {
  connected: [source],
  disconnected: [],
  assets_without_source: [],
  counts: { connected: 1, disconnected: 0, without_source: 0 },
}

function stubs() {
  return { Chart: ChartStub, Select: SelectStub }
}

function modelWithDeployment(payload: MlDeployPayload): MlModel {
  return {
    ...model,
    deployment: payload.deployment,
    edge: {
      ...model.edge,
      broker_url: payload.edge?.broker_url ?? model.edge.broker_url,
      topic: payload.edge?.topic ?? model.edge.topic,
      api_key_prefix: 'edge-ab12',
      last_contact_at: new Date().toISOString(),
      status: { connected: true, computer: 'gateway-01', messages: 12 },
    },
  }
}

async function loadAndTrain(wrapper: Awaited<ReturnType<typeof mountView>>['wrapper']) {
  await wrapper.find('[data-test="load-data"]').trigger('click')
  await flushPromises()
  await wrapper.find('[data-test="step-tab-3"]').trigger('click')
  await flushPromises()
  await wrapper.find('[data-test="train"]').trigger('click')
  await flushPromises()
}

describe('Machine Learning · treino e implantação', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.fetchSourcesGrouped.mockResolvedValue(grouped)
    mocks.fetchDataset.mockResolvedValue(dataset)
    mocks.listModels.mockResolvedValue({
      count: 1,
      next: null,
      previous: null,
      results: [model],
    })
    mocks.createModel.mockResolvedValue(model)
    mocks.getModel.mockResolvedValue(model)
    mocks.fetchEvents.mockResolvedValue({ count: 0, results: [] })
    mocks.downloadEdgePackage.mockResolvedValue(new Blob(['zip']))
    mocks.deleteModel.mockResolvedValue(undefined)
    mocks.deployModel.mockImplementation((_id: string, payload: MlDeployPayload) =>
      Promise.resolve(modelWithDeployment(payload)),
    )
  })

  it('avisa quando nenhum ativo possui fonte MQTT e bloqueia o avanço', async () => {
    mocks.fetchSourcesGrouped.mockResolvedValue(emptyGrouped)

    const { wrapper } = await mountView(MLTrainingView, { stubs: stubs() })
    await flushPromises()

    expect(wrapper.find('[data-test="no-sources"]').text()).toContain(
      'Nenhum ativo com fonte MQTT cadastrada',
    )
    expect(wrapper.find('[data-test="load-data"]').attributes('disabled')).toBeDefined()
    expect(wrapper.find('[data-test="step-tab-2"]').attributes('disabled')).toBeDefined()
    wrapper.unmount()
  })

  it('carrega as variáveis no passo 2 e pré-seleciona temperatura e vibração', async () => {
    const { wrapper } = await mountView(MLTrainingView, {
      route: '/?asset=asset-1',
      stubs: stubs(),
    })
    await flushPromises()
    await flushPromises()

    await wrapper.find('[data-test="load-data"]').trigger('click')
    await flushPromises()

    expect(mocks.fetchDataset).toHaveBeenCalledWith(
      'source-1',
      expect.objectContaining({ start: expect.any(String), end: expect.any(String) }),
    )
    expect(wrapper.find('[data-test="step-variables"]').exists()).toBe(true)

    const temperature = wrapper.find('[data-test="var-temperature"] input')
      .element as HTMLInputElement
    const vibration = wrapper.find('[data-test="var-vibration"] input').element as HTMLInputElement
    const pressure = wrapper.find('[data-test="var-pressure"] input').element as HTMLInputElement
    expect(temperature.checked).toBe(true)
    expect(vibration.checked).toBe(true)
    expect(pressure.checked).toBe(false)
    expect(wrapper.text()).toContain('Temperatura')
    expect(wrapper.text()).not.toContain('Estado')
    wrapper.unmount()
  })

  it('envia ao treino apenas as variáveis marcadas e as falhas marcadas', async () => {
    const { wrapper } = await mountView(MLTrainingView, {
      route: '/?asset=asset-1',
      stubs: stubs(),
    })
    await flushPromises()
    await flushPromises()

    await wrapper.find('[data-test="load-data"]').trigger('click')
    await flushPromises()

    const chart = wrapper.findComponent(ChartStub)
    const options = chart.props('options') as { onClick?: (event: unknown) => void }
    options.onClick?.({ elements: [{ index: 2 }] })
    await flushPromises()
    expect(wrapper.find('[data-test="marks-count"]').text()).toContain('1 falha')

    await wrapper.find('[data-test="step-tab-3"]').trigger('click')
    await flushPromises()
    await wrapper.find('[data-test="train"]').trigger('click')
    await flushPromises()

    expect(mocks.createModel).toHaveBeenCalledTimes(1)
    const payload = mocks.createModel.mock.calls[0][0]
    expect(payload.variables).toEqual(['temperature', 'vibration'])
    expect(payload.failures_marked).toEqual([readings[2].t])
    expect(payload.readings).toHaveLength(24)
    expect(payload.readings[0].v).toEqual({ temperature: 60, vibration: 2 })
    expect(payload.readings[0].v.pressure).toBeUndefined()
    expect(payload.asset).toBe('asset-1')
    expect(payload.source).toBe('source-1')
    expect(payload.origin).toBe('history')
    expect(payload.persistence).toBe(3)
    expect(payload.max_gap_minutes).toBe(30)
    wrapper.unmount()
  })

  it('ativa o detector em background pela rota de deploy', async () => {
    const { wrapper } = await mountView(MLTrainingView, {
      route: '/?asset=asset-1',
      stubs: stubs(),
    })
    await flushPromises()
    await flushPromises()

    await loadAndTrain(wrapper)
    await wrapper.find('[data-test="step-tab-4"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-test="step-deploy"]').exists()).toBe(true)

    await wrapper.find('[data-test="deploy-background"]').trigger('click')
    await flushPromises()

    expect(mocks.deployModel).toHaveBeenCalledWith(
      'model-1',
      expect.objectContaining({
        deployment: 'background',
        persistence: 3,
        max_gap_minutes: 30,
      }),
    )
    expect(wrapper.find('[data-test="deploy-background"]').text()).toContain('Desativar')
    wrapper.unmount()
  })

  it('baixa o pacote edge do sistema selecionado', async () => {
    const { wrapper } = await mountView(MLTrainingView, {
      route: '/?asset=asset-1',
      stubs: stubs(),
    })
    await flushPromises()
    await flushPromises()

    await loadAndTrain(wrapper)
    await wrapper.find('[data-test="step-tab-4"]').trigger('click')
    await flushPromises()

    await wrapper.find('[data-test="deploy-edge"]').trigger('click')
    await flushPromises()
    expect(mocks.deployModel).toHaveBeenCalledWith(
      'model-1',
      expect.objectContaining({
        deployment: 'edge',
        edge: {
          broker_url: '127.0.0.1:1883',
          topic: 'fabrica/linha1/compressor',
        },
      }),
    )

    await wrapper.find('[data-test="download-edge"]').trigger('click')
    await flushPromises()

    expect(mocks.downloadEdgePackage).toHaveBeenCalledWith('model-1', 'windows')
    wrapper.unmount()
  })

  it('mantém os controles desabilitados para perfis sem telemetry.manage', async () => {
    const { wrapper } = await mountView(MLTrainingView, {
      route: '/?asset=asset-1',
      permissions: ['telemetry.view'],
      stubs: stubs(),
    })
    await flushPromises()
    await flushPromises()

    expect(wrapper.find('[data-test="readonly-notice"]').text()).toContain('somente leitura')

    await wrapper.find('[data-test="load-data"]').trigger('click')
    await flushPromises()
    await wrapper.find('[data-test="step-tab-3"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-test="train"]').attributes('disabled')).toBeDefined()

    await wrapper.find('[data-test="step-tab-4"]').trigger('click')
    await flushPromises()
    const openButton = wrapper.find('[data-test="open-model"]')
    expect(openButton.exists()).toBe(true)
    await openButton.trigger('click')
    await flushPromises()

    await wrapper.find('[data-test="step-tab-4"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-test="download-edge"]').attributes('disabled')).toBeDefined()
    expect(wrapper.find('[data-test="deploy-background"]').attributes('disabled')).toBeDefined()
    wrapper.unmount()
  })
})
