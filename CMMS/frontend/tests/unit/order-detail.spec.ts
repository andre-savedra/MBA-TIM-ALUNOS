import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'

import OrderDetailView from '@/views/OrderDetailView.vue'
import { mountView, testUser } from '../helpers'
import { DialogStub } from '../stubs'
import type { Order } from '@/api/types'

const mocks = vi.hoisted(() => ({
  getOrder: vi.fn(),
  orderAction: vi.fn(),
  fetchDirectory: vi.fn(),
}))

vi.mock('@/api/orders', () => ({
  getOrder: (...args: unknown[]) => mocks.getOrder(...args),
  orderAction: (...args: unknown[]) => mocks.orderAction(...args),
}))

vi.mock('@/api/users', () => ({
  fetchDirectory: () => mocks.fetchDirectory(),
}))

function makeOrder(overrides: Partial<Order> = {}): Order {
  return {
    id: 'order-1',
    number: 15,
    asset: 'asset-1',
    asset_detail: {
      id: 'asset-1',
      name: 'Compressor',
      code: 'CMP-1',
      asset_type: 'equipamento',
      operational_status: 'operando',
      plant_unit: 'unit-1',
      plant_unit_name: 'Unidade 1',
      department: 'dept-1',
      department_name: 'Depto',
      line: 'line-1',
      line_name: 'Linha 1',
      parent: null,
      depth: 1,
      path: '/u/l/a/',
      is_archived: false,
    },
    description: 'Vibração no mancal',
    priority: 'alta',
    priority_display: 'Alta',
    due_date: '2026-12-01',
    status: 'em_execucao',
    status_display: 'Em execução',
    assignee: 'user-manutencao',
    assignee_name: 'Usuário manutencao',
    assignee_display: 'Usuário manutencao',
    assignee_active: true,
    due_state: 'vencendo',
    opened_at: '2026-11-20T10:00:00-03:00',
    started_at: '2026-11-21T10:00:00-03:00',
    closed_at: null,
    closed_late: false,
    created_at: '2026-11-20T09:00:00-03:00',
    events: [],
    ...overrides,
  }
}

describe('Detalhe da ordem', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.getOrder.mockResolvedValue(makeOrder())
    mocks.orderAction.mockResolvedValue(
      makeOrder({ status: 'encerrada', status_display: 'Encerrada', closed_at: '2026-11-22T10:00:00-03:00' }),
    )
    mocks.fetchDirectory.mockResolvedValue([])
  })

  it('exige o serviço executado antes de encerrar', async () => {
    const { wrapper } = await mountView(OrderDetailView, {
      role: 'manutencao',
      route: '/orders/order-1',
      stubs: { Dialog: DialogStub },
    })
    await flushPromises()

    const closeButton = wrapper.findAll('button').find((button) => button.text().includes('Encerrar'))
    await closeButton?.trigger('click')
    const confirm = wrapper.findAll('button').find((button) => button.text().includes('Confirmar'))
    await confirm?.trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain('Descreva o serviço executado.')
    expect(mocks.orderAction).not.toHaveBeenCalled()
  })

  it('envia o encerramento com serviço e horas', async () => {
    const { wrapper } = await mountView(OrderDetailView, {
      role: 'manutencao',
      route: '/orders/order-1',
      stubs: { Dialog: DialogStub },
    })
    await flushPromises()

    const closeButton = wrapper.findAll('button').find((button) => button.text().includes('Encerrar'))
    await closeButton?.trigger('click')
    await wrapper.find('#service').setValue('Substituição do rolamento')
    const confirm = wrapper.findAll('button').find((button) => button.text().includes('Confirmar'))
    await confirm?.trigger('click')
    await flushPromises()

    expect(mocks.orderAction).toHaveBeenCalledWith(
      'order-1',
      'close',
      expect.objectContaining({ executed_service: 'Substituição do rolamento' }),
    )
    expect(wrapper.text()).toContain('Encerrada')
  })

  it('mantém o botão de encerrar oculto para operador', async () => {
    const { wrapper } = await mountView(OrderDetailView, {
      role: 'operador',
      route: '/orders/order-1',
    })
    await flushPromises()

    expect(wrapper.findAll('button').some((button) => button.text().includes('Encerrar'))).toBe(false)
    expect(wrapper.text()).toContain('Vibração no mancal')
  })

  it('exibe o responsável sem perfil ativo', async () => {
    mocks.getOrder.mockResolvedValue(
      makeOrder({ assignee_active: false, assignee_display: 'Sem responsável ativo' }),
    )
    const { wrapper } = await mountView(OrderDetailView, {
      role: 'analista_manutencao',
      route: '/orders/order-1',
    })
    await flushPromises()

    expect(wrapper.text()).toContain('Sem responsável ativo')
    expect(testUser('analista_manutencao').id).not.toBe('user-manutencao')
  })
})
