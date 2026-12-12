import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'

import DashboardView from '@/views/DashboardView.vue'
import { mountView } from '../helpers'
import { SelectStub } from '../stubs'
import type { Order } from '@/api/types'

const mocks = vi.hoisted(() => ({
  listOrders: vi.fn(),
  exportOrders: vi.fn(),
  downloadBlob: vi.fn(),
  listPlantUnits: vi.fn(),
  listDepartments: vi.fn(),
  fetchAsset: vi.fn(),
  fetchLine: vi.fn(),
  autocompleteAssets: vi.fn(),
  autocompleteLines: vi.fn(),
}))

vi.mock('@/api/orders', () => ({
  listOrders: (...args: unknown[]) => mocks.listOrders(...args),
  exportOrders: (...args: unknown[]) => mocks.exportOrders(...args),
  downloadBlob: (...args: unknown[]) => mocks.downloadBlob(...args),
}))

vi.mock('@/api/inventory', () => ({
  listPlantUnits: () => mocks.listPlantUnits(),
  listDepartments: () => mocks.listDepartments(),
  fetchAsset: (...args: unknown[]) => mocks.fetchAsset(...args),
  fetchLine: (...args: unknown[]) => mocks.fetchLine(...args),
  autocompleteAssets: (...args: unknown[]) => mocks.autocompleteAssets(...args),
  autocompleteLines: (...args: unknown[]) => mocks.autocompleteLines(...args),
}))

function order(overrides: Partial<Order>): Order {
  return {
    id: 'order-1',
    number: 1,
    asset: 'asset-1',
    asset_detail: {
      id: 'asset-1',
      name: 'Compressor',
      code: 'CMP-1',
      asset_type: 'equipamento',
      operational_status: 'operando',
      plant_unit: 'unit-1',
      department: 'dept-1',
      line: 'line-1',
      parent: null,
      depth: 1,
      path: '/unit-1/line-1/asset-1/',
      is_archived: false,
      line_name: 'Linha 1',
      plant_unit_name: 'Unidade 1',
    },
    description: 'Falha',
    priority: 'media',
    priority_display: 'Média',
    due_date: '2026-12-01',
    status: 'aberta',
    status_display: 'Aberta',
    assignee: null,
    assignee_name: null,
    assignee_display: 'Sem responsável',
    assignee_active: null,
    due_state: 'no_prazo',
    opened_at: '2026-11-20T10:00:00-03:00',
    started_at: null,
    closed_at: null,
    closed_late: false,
    created_at: '2026-11-20T10:00:00-03:00',
    ...overrides,
  }
}

const overdue = order({ id: 'o1', number: 1, due_state: 'atrasada', due_date: '2026-11-20' })
const soon = order({ id: 'o2', number: 2, due_state: 'vencendo', due_date: '2026-11-30' })
const onTime = order({ id: 'o3', number: 3, due_state: 'no_prazo', due_date: '2026-12-20' })

function response(overrides: Record<string, unknown> = {}) {
  return {
    count: 3,
    next: null,
    previous: null,
    results: [overdue, soon, onTime],
    summary: {
      total: 3,
      open_total: 3,
      overdue: 1,
      due_soon: 1,
      on_time: 1,
      closed: 0,
      closed_late: 0,
      due_soon_days: 5,
      requests: 0,
    },
    sections: { atrasada: [overdue], vencendo: [soon], no_prazo: [onTime] },
    ...overrides,
  }
}

describe('Dashboard de manutenção', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.listOrders.mockResolvedValue(response())
    mocks.exportOrders.mockResolvedValue(new Blob(['csv']))
    mocks.listPlantUnits.mockResolvedValue({ results: [] })
    mocks.listDepartments.mockResolvedValue({ results: [] })
    mocks.autocompleteAssets.mockResolvedValue([])
    mocks.autocompleteLines.mockResolvedValue([])
  })

  it('renderiza os indicadores e as três seções de prazo', async () => {
    const { wrapper } = await mountView(DashboardView, { stubs: { Select: SelectStub } })
    await flushPromises()

    const text = wrapper.text()
    expect(text).toContain('Ordens abertas')
    expect(text).toContain('Atrasadas')
    expect(text).toContain('Vencendo em até 5 dias')
    expect(text).toContain('Encerradas no período')
    expect(text).toContain('OM-1')
    expect(text).toContain('OM-2')
    expect(text).toContain('OM-3')
    expect(wrapper.findAll('.order-section')).toHaveLength(3)
  })

  it('mostra estado vazio na seção sem ordens e indicador zero', async () => {
    const emptySection = response()
    emptySection.summary.on_time = 0
    emptySection.sections.no_prazo = []
    mocks.listOrders.mockResolvedValue(emptySection)

    const { wrapper } = await mountView(DashboardView, { stubs: { Select: SelectStub } })
    await flushPromises()

    expect(wrapper.text()).toContain('Nenhuma ordem nesta seção.')
    expect(wrapper.text()).toContain('Encerradas no período')
  })

  it('exporta usando os mesmos filtros, sem paginação', async () => {
    const { wrapper } = await mountView(DashboardView, {
      route: '/?plant_unit=unit-1&status=aberta',
      stubs: { Select: SelectStub },
    })
    await flushPromises()

    await wrapper.find('[data-test="export"]').trigger('click')
    await flushPromises()

    expect(mocks.exportOrders).toHaveBeenCalledTimes(1)
    const params = mocks.exportOrders.mock.calls[0][0]
    expect(params).toMatchObject({ plant_unit: 'unit-1', status: 'aberta', ordering: 'due_date' })
    expect(params.page).toBeUndefined()
    expect(mocks.downloadBlob).toHaveBeenCalled()
  })

  it('restaura os filtros a partir da URL ao recarregar', async () => {
    const { wrapper } = await mountView(DashboardView, {
      route: '/?plant_unit=unit-9&status=aberta',
      stubs: { Select: SelectStub },
    })
    await flushPromises()

    const params = mocks.listOrders.mock.calls.at(-1)?.[0]
    expect(params).toMatchObject({ plant_unit: 'unit-9', status: 'aberta' })
    expect(wrapper.find('#filter-unit').exists()).toBe(true)
  })
})
