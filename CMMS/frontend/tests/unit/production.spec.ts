import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import ProductionView from '@/views/ProductionView.vue'
import { mountView } from '../helpers'
import { ChartStub, DialogStub, SelectStub } from '../stubs'

const mocks = vi.hoisted(() => ({
  fetchSourcesGrouped: vi.fn(),
  fetchLatest: vi.fn(),
  fetchHistory: vi.fn(),
  fetchVariables: vi.fn(),
  fetchSeries: vi.fn(),
}))

vi.mock('@/api/telemetry', () => ({
  fetchSourcesGrouped: () => mocks.fetchSourcesGrouped(),
  fetchLatest: (...args: unknown[]) => mocks.fetchLatest(...args),
  fetchHistory: (...args: unknown[]) => mocks.fetchHistory(...args),
  fetchVariables: (...args: unknown[]) => mocks.fetchVariables(...args),
  fetchSeries: (...args: unknown[]) => mocks.fetchSeries(...args),
}))

const source = {
  id: 'source-1',
  asset: 'asset-1',
  asset_name: 'Compressor Principal',
  asset_code: 'CMP-1',
  asset_path: '/u/l/a/',
  line_name: 'Linha 1',
  plant_unit_name: 'Unidade 1',
  topic: 'fabrica/linha1/compressor',
  expected_variables: ['temperatura'],
  inactivity_limit_minutes: 30,
  is_active: true,
  description: '',
  last_message_at: new Date().toISOString(),
  connected: true,
  created_at: new Date().toISOString(),
}

const stale = {
  ...source,
  id: 'source-2',
  asset_name: 'Bomba Antiga',
  topic: 'fabrica/linha1/bomba',
  connected: false,
  last_message_at: '2026-01-01T00:00:00-03:00',
}

const message = {
  id: 'msg-1',
  source: 'source-1',
  source_name: 'Compressor Principal',
  topic: 'fabrica/linha1/compressor',
  received_at: new Date().toISOString(),
  payload: { temperatura: 70, estado: 'ligado' },
  raw_payload: '{"temperatura":70,"estado":"ligado"}',
  status: 'accepted',
  status_display: 'Aceita',
  error: '',
}

async function settle(): Promise<void> {
  for (let index = 0; index < 8; index += 1) {
    await vi.advanceTimersByTimeAsync(0)
    await Promise.resolve()
  }
}

describe('Dados de produção', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.clearAllMocks()
    mocks.fetchSourcesGrouped.mockResolvedValue({
      connected: [source],
      disconnected: [stale],
      assets_without_source: [],
      counts: { connected: 1, disconnected: 1, without_source: 0 },
    })
    mocks.fetchLatest.mockResolvedValue({
      source: 'source-1',
      asset: 'Compressor Principal',
      connected: true,
      last_received_at: new Date().toISOString(),
      has_recent_data: true,
      messages: [message],
      latest_payload: message.payload,
      count: 1,
    })
    mocks.fetchHistory.mockResolvedValue({
      count: 1,
      page: 1,
      page_size: 10,
      results: [message],
      empty: false,
      empty_message: '',
    })
    mocks.fetchVariables.mockResolvedValue({
      variables: [
        { name: 'temperatura', numeric: true, count: 1 },
        { name: 'estado', numeric: false, count: 1 },
      ],
    })
    mocks.fetchSeries.mockImplementation((_id: string, variable: string) => {
      if (variable === 'estado') {
        return Promise.resolve({
          variable,
          numeric: false,
          points: [],
          gaps: 1,
          message: 'A variável selecionada não é numérica e não pode ser plotada.',
        })
      }
      return Promise.resolve({
        variable,
        numeric: true,
        points: [
          { timestamp: '2026-01-01T10:00:00-03:00', value: 70 },
          { timestamp: '2026-01-01T10:05:00-03:00', value: null },
          { timestamp: '2026-01-01T10:10:00-03:00', value: 72 },
        ],
        gaps: 1,
      })
    })
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('lista conectados e sem comunicação e mostra o último JSON', async () => {
    const { wrapper } = await mountView(ProductionView, {
      stubs: { Chart: ChartStub, Select: SelectStub, Dialog: DialogStub },
    })
    await settle()

    const text = wrapper.text()
    expect(text).toContain('Compressor Principal')
    expect(text).toContain('Bomba Antiga')
    expect(text).toContain('Sem comunicação recente')
    expect(text).toContain('"temperatura": 70')
    expect(text).toContain('fabrica/linha1/compressor')
  })

  it('pausa e retoma a atualização periódica', async () => {
    const { wrapper } = await mountView(ProductionView, {
      stubs: { Chart: ChartStub, Select: SelectStub, Dialog: DialogStub },
    })
    await settle()
    const callsBefore = mocks.fetchLatest.mock.calls.length

    await wrapper.find('[data-test="pause"]').trigger('click')
    await vi.advanceTimersByTimeAsync(15000)
    expect(mocks.fetchLatest.mock.calls.length).toBe(callsBefore)

    await wrapper.find('[data-test="pause"]').trigger('click')
    await vi.advanceTimersByTimeAsync(5000)
    expect(mocks.fetchLatest.mock.calls.length).toBeGreaterThan(callsBefore)
  })

  it('mostra o histórico e preserva o JSON original', async () => {
    const { wrapper } = await mountView(ProductionView, {
      stubs: { Chart: ChartStub, Select: SelectStub, Dialog: DialogStub },
    })
    await settle()

    expect(wrapper.text()).toContain('Aceita')
    expect(wrapper.text()).toContain('"estado": "ligado"')
  })

  it('informa quando a variável não é numérica', async () => {
    const { wrapper } = await mountView(ProductionView, {
      stubs: { Chart: ChartStub, Select: SelectStub, Dialog: DialogStub },
    })
    await settle()

    const select = wrapper.findComponent(SelectStub)
    select.vm.$emit('update:modelValue', 'estado')
    select.vm.$emit('change')
    await settle()

    expect(wrapper.find('[data-test="non-numeric"]').text()).toContain('não é numérica')
    expect(mocks.fetchSeries).toHaveBeenCalledWith(
      'source-1',
      'estado',
      expect.any(Object),
    )
  })

  it('agrupa variáveis aninhadas por nível do JSON', async () => {
    mocks.fetchVariables.mockResolvedValue({
      variables: [
        { name: 'sensorId', numeric: false, count: 1, group: '', label: 'sensorId' },
        { name: 'data[].data.velX', numeric: true, count: 1, group: 'data[].data', label: 'velX' },
        {
          name: 'data[].data.surfaceTemperature',
          numeric: true,
          count: 1,
          group: 'data[].data',
          label: 'surfaceTemperature',
        },
      ],
    })
    const { wrapper } = await mountView(ProductionView, {
      stubs: { Chart: ChartStub, Select: SelectStub, Dialog: DialogStub },
    })
    await settle()
    const options = wrapper.findComponent(SelectStub).props('options') as Array<{
      label: string
      items: Array<{ name: string; label: string }>
    }>
    expect(options[0].label).toBe('data[ ] › data')
    expect(options[0].items.map((item) => item.label)).toEqual(['velX', 'surfaceTemperature'])
    expect(options[1].label).toBe('Raiz da mensagem')
    expect(options[1].items[0].label).toBe('sensorId (texto)')
  })

  it('abre o Machine Learning com o ativo selecionado', async () => {
    const { wrapper, router } = await mountView(ProductionView, {
      stubs: { Chart: ChartStub, Select: SelectStub, Dialog: DialogStub },
      route: '/production',
    })
    await settle()
    await wrapper.find('[data-test="open-ml"]').trigger('click')
    await settle()
    expect(router.currentRoute.value.name).toBe('ml')
    expect(router.currentRoute.value.query.source).toBe('source-1')
  })
})

