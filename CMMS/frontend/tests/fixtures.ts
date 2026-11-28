import type { Order, OrderDetail } from '@/types/models'

export function makeOrder(overrides: Partial<Order> = {}): Order {
  return {
    id: 1,
    number: 'OM-00001',
    title: 'Troca de correia',
    asset: 'asset-1',
    asset_name: 'Ativo A',
    asset_code: 'AT-001',
    plant_unit: 'unit-1',
    plant_unit_name: 'Unidade Fabril A',
    department_name: 'Departamento A',
    line_name: 'Linha A',
    status: 'aberta',
    status_display: 'Aberta',
    priority: 'media',
    priority_display: 'Média',
    assignee: null,
    assignee_name: null,
    due_date: '2026-12-01',
    deadline_state: 'vencendo',
    opened_at: '2026-11-20T10:00:00-03:00',
    closed_at: null,
    ...overrides,
  }
}

export function makeOrderDetail(overrides: Partial<OrderDetail> = {}): OrderDetail {
  return {
    ...makeOrder(),
    description: 'Correia desgastada',
    requested_by_name: 'Operador',
    started_at: null,
    executed_service: '',
    hours_worked: null,
    materials: '',
    cancellation_reason: '',
    closed_late: false,
    created_at: '2026-11-20T10:00:00-03:00',
    updated_at: '2026-11-20T10:00:00-03:00',
    events: [
      {
        id: 1,
        event_type: 'created',
        from_status: '',
        to_status: 'solicitada',
        actor_name: 'Operador',
        message: 'Ordem criada.',
        created_at: '2026-11-20T10:00:00-03:00',
      },
    ],
    ...overrides,
  }
}
