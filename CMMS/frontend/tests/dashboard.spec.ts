import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import PrimeVue from 'primevue/config'
import ToastService from 'primevue/toastservice'

import DashboardView from '@/views/DashboardView.vue'
import { makeOrder } from './fixtures'

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), back: vi.fn() }),
}))

vi.mock('@/api/inventory', () => ({
  fetchPlantUnits: vi.fn(async () => ({ count: 0, results: [] })),
  fetchDepartments: vi.fn(async () => ({ count: 0, results: [] })),
  searchAssets: vi.fn(async () => []),
  searchLines: vi.fn(async () => []),
}))

vi.mock('@/api/orders', async () => {
  const actual = await vi.importActual<typeof import('@/api/orders')>('@/api/orders')
  return {
    ...actual,
    listOrders: vi.fn(),
    downloadOrdersCsv: vi.fn(),
  }
})

import { listOrders } from '@/api/orders'

const summary = { total: 3, open: 3, overdue: 1, due_soon: 1, closed: 0, closed_period: 0 }

function mockOrders() {
  vi.mocked(listOrders).mockImplementation(async (params) => {
    const base = { count: 1, next: null, previous: null, summary }
    if (params.due_to && !params.due_from) {
      return { ...base, results: [makeOrder({ id: 10, number: 'OM-00010', deadline_state: 'atrasada' })] }
    }
    if (params.due_from && params.due_to) {
      return { ...base, results: [makeOrder({ id: 11, number: 'OM-00011', deadline_state: 'vencendo' })] }
    }
    if (params.due_from) {
      return { ...base, results: [makeOrder({ id: 12, number: 'OM-00012', deadline_state: 'no_prazo' })] }
    }
    return { ...base, results: [makeOrder({ id: 1, number: 'OM-00001' })] }
  })
}

function mountDashboard() {
  return mount(DashboardView, {
    global: {
      plugins: [PrimeVue, ToastService],
      stubs: {
        RouterLink: { template: '<a><slot /></a>' },
      },
    },
  })
}

describe('DashboardView', () => {
  it('renderiza indicadores e seções de ordens', async () => {
    mockOrders()
    const wrapper = mountDashboard()
    await flushPromises()

    const text = wrapper.text()
    expect(text).toContain('Ordens abertas')
    expect(text).toContain('Atrasadas')
    expect(text).toContain('Vencendo em até 5 dias')
    expect(text).toContain('Dentro do prazo')
    expect(text).toContain('OM-00001')
    expect(text).toContain('OM-00010')
  })

  it('carrega as três seções com filtros de prazo distintos', async () => {
    mockOrders()
    mountDashboard()
    await flushPromises()

    const calls = vi.mocked(listOrders).mock.calls.map(([params]) => params)
    expect(calls.some((params) => params.due_to && !params.due_from)).toBe(true)
    expect(calls.some((params) => params.due_from && params.due_to)).toBe(true)
    expect(calls.some((params) => params.due_from && !params.due_to)).toBe(true)
    calls.forEach((params) => {
      if (params.status === 'solicitada,aberta,em_execucao') {
        expect(params.ordering).toBe('due_date')
        expect(params.page_size).toBe(5)
      }
    })
  })
})
