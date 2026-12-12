import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import PrimeVue from 'primevue/config'

import MlDeployStep from '@/components/ml/MlDeployStep.vue'
import { makeRouter } from '../helpers'
import { DialogStub, SelectStub } from '../stubs'

const model = {
  id: 'model-1',
  name: 'Detector compressor',
  asset: 'asset-1',
  asset_name: 'Compressor Principal',
  asset_code: 'CMP-1',
  source: 'source-1',
  source_topic: 'fabrica/linha1/compressor',
  origin: 'history',
  variables: ['temperatura'],
  metrics: {
    readings: 40,
    normal: 40,
    failures_marked: 0,
    failures_detected: 0,
    false_alarms: 0,
    false_alarm_rate: 0,
    threshold: 2.5,
    reason: 'Estatístico',
    discarded: [],
    warning: '',
    period: { start: null, end: null },
    historical_orders: 0,
    scores: [],
  },
  failures_marked: [],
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

function mountStep(overrides: Record<string, unknown> = {}) {
  const router = makeRouter()
  return mount(MlDeployStep, {
    props: {
      model: model as never,
      models: [model] as never,
      events: [],
      eventsLoading: false,
      saving: false,
      downloading: false,
      deleting: false,
      error: '',
      canManage: true,
      now: Date.now(),
      ...overrides,
    },
    global: {
      plugins: [createPinia(), router, PrimeVue],
      stubs: {
        Select: SelectStub,
        DataTable: true,
        Column: true,
        Dialog: DialogStub,
      },
    },
  })
}

describe('MlDeployStep — broker local', () => {
  it('usa TCP 127.0.0.1:1883 como padrão e permite digitar sem apagar', async () => {
    const wrapper = mountStep()
    const input = wrapper.get('[data-test="edge-broker"]')
    expect((input.element as HTMLInputElement).value).toBe('127.0.0.1:1883')

    await input.setValue('127.0.0.1:1883')

    // O painel atualiza o modelo a cada 5 s: a digitação precisa sobreviver.
    await wrapper.setProps({
      model: {
        ...model,
        runtime: { ...model.runtime, evaluated: 12 },
        edge: { ...model.edge, broker_url: '' },
      } as never,
    })

    expect((input.element as HTMLInputElement).value).toBe('127.0.0.1:1883')
  })

  it('sincroniza apenas ao abrir outro modelo', async () => {
    const wrapper = mountStep()
    const input = wrapper.get('[data-test="edge-broker"]')
    await input.setValue('10.0.0.5:1883')

    await wrapper.setProps({
      model: {
        ...model,
        id: 'model-2',
        edge: { ...model.edge, broker_url: 'mqtt://192.168.0.10:1883', topic: 'x/y' },
      } as never,
    })

    expect((input.element as HTMLInputElement).value).toBe('mqtt://192.168.0.10:1883')
  })
})
