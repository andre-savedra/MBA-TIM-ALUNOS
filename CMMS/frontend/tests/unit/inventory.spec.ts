import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'

import InventoryView from '@/views/InventoryView.vue'
import AssetMqttDialog from '@/components/AssetMqttDialog.vue'
import InventoryFormDialog from '@/components/InventoryFormDialog.vue'
import { mountView } from '../helpers'
import { SelectStub } from '../stubs'
import { mount } from '@vue/test-utils'
import PrimeVue from 'primevue/config'
import type { InventoryTreeNode } from '@/api/types'
import { ToggleSwitchStub } from '../stubs'

const DialogStub = {
  name: 'Dialog',
  props: ['visible'],
  template: '<div v-if="visible"><slot /></div>',
}

const mocks = vi.hoisted(() => ({
  fetchTree: vi.fn(),
  fetchNodeOrders: vi.fn(),
  createNode: vi.fn(),
  updateNode: vi.fn(),
  archiveNode: vi.fn(),
  deleteNode: vi.fn(),
}))

vi.mock('@/api/inventory', () => ({
  fetchTree: () => mocks.fetchTree(),
  fetchNodeOrders: (...args: unknown[]) => mocks.fetchNodeOrders(...args),
  createNode: (...args: unknown[]) => mocks.createNode(...args),
  updateNode: (...args: unknown[]) => mocks.updateNode(...args),
  archiveNode: (...args: unknown[]) => mocks.archiveNode(...args),
  deleteNode: (...args: unknown[]) => mocks.deleteNode(...args),
  autocompleteAssets: vi.fn().mockResolvedValue([]),
  autocompleteLines: vi.fn().mockResolvedValue([]),
}))

const tree: InventoryTreeNode[] = [
  {
    id: 'unit-1',
    kind: 'plant_unit',
    name: 'Unidade A',
    code: 'UA',
    departments: [
      {
        id: 'dept-1',
        kind: 'department',
        name: 'Departamento A',
        code: 'DA',
        lines: [
          {
            id: 'line-1',
            kind: 'line',
            name: 'Linha A',
            code: 'LA',
            assets: [
              {
                id: 'asset-1',
                kind: 'asset',
                name: 'Compressor',
                code: 'CMP-1',
                depth: 1,
                operational_status: 'operando',
                children: [
                  {
                    id: 'asset-2',
                    kind: 'asset',
                    name: 'Ativo Filho',
                    code: 'FILHO',
                    depth: 2,
                    operational_status: 'parado',
                    children: [],
                  },
                ],
              },
              {
                id: 'asset-3',
                kind: 'asset',
                name: 'Outro Ativo',
                code: 'OUTRO',
                depth: 1,
                operational_status: 'operando',
                children: [],
              },
            ],
          },
        ],
      },
    ],
  },
]

const order = {
  id: 'order-1',
  number: 7,
  asset_detail: { name: 'Ativo Filho', line_name: 'Linha A' },
  status: 'aberta',
  status_display: 'Aberta',
  due_state: 'vencendo',
  due_date: '2026-12-01',
  assignee_display: 'Sem responsável',
  origin: 'Unidade A / Departamento A / Linha A / Compressor / Ativo Filho',
}

describe('Inventário', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.fetchTree.mockResolvedValue(tree)
    mocks.fetchNodeOrders.mockResolvedValue({
      orders: [order],
      orders_count: 1,
      empty: false,
      empty_message: '',
    })
  })

  it('renderiza a árvore e agrega ordens dos descendentes com origem', async () => {
    const { wrapper } = await mountView(InventoryView)
    await flushPromises()

    const text = wrapper.text()
    expect(text).toContain('Unidade A')
    expect(text).toContain('Departamento A')
    expect(text).toContain('Linha A')
    expect(text).toContain('Compressor')
    expect(text).toContain('#7')
    expect(text).toContain('Ativo Filho')
    expect(mocks.fetchNodeOrders).toHaveBeenCalledWith('plant_unit', 'unit-1')
  })

  it('filtra a árvore por nome ou código e expande correspondências', async () => {
    const { wrapper } = await mountView(InventoryView)
    await flushPromises()

    await wrapper.find('[data-test="tree-search"]').setValue('FILHO')
    await flushPromises()

    const text = wrapper.text()
    expect(text).toContain('Ativo Filho')
    expect(text).not.toContain('Outro Ativo')
  })

  it('exibe estado vazio do nó sem ordens', async () => {
    mocks.fetchNodeOrders.mockResolvedValue({
      orders: [],
      orders_count: 0,
      empty: true,
      empty_message: 'Nenhuma ordem vinculada a este nó do inventário.',
    })
    const { wrapper } = await mountView(InventoryView)
    await flushPromises()

    expect(wrapper.text()).toContain('Nenhuma ordem vinculada a este nó do inventário.')
  })
})

describe('AssetMqttDialog', () => {
  it('emite o tópico e as variáveis do ativo', async () => {
    const wrapper = mount(AssetMqttDialog, {
      props: {
        visible: true,
        asset: { id: 'asset-1', name: 'Torno CNC', code: 'PAT-1' },
        source: null,
      },
      global: {
        plugins: [PrimeVue],
        stubs: { teleport: true, Dialog: DialogStub, ToggleSwitch: ToggleSwitchStub },
      },
    })

    await wrapper.find('#mqtt-topic').setValue('senai/linha-cnc/torno-01')
    await wrapper.find('#mqtt-variables').setValue('temperatura, motor.rpm')
    await wrapper.find('form').trigger('submit')

    expect(wrapper.emitted('save')?.[0]?.[0]).toMatchObject({
      topic: 'senai/linha-cnc/torno-01',
      expected_variables: ['temperatura', 'motor.rpm'],
      inactivity_limit_minutes: 30,
      is_active: true,
    })
  })
})

describe('InventoryFormDialog', () => {
  it('emite o payload de criação de ativo com a linha de contexto', async () => {
    const wrapper = mount(InventoryFormDialog, {
      props: {
        visible: true,
        kind: 'asset',
        node: null,
        context: { lineId: 'line-1' },
      },
      global: { plugins: [PrimeVue], stubs: { teleport: true, Select: SelectStub, Dialog: DialogStub } },
    })

    await wrapper.find('#node-name').setValue('Novo Ativo')
    await wrapper.find('#node-code').setValue('NOVO-1')
    await wrapper.find('form').trigger('submit')

    const payload = wrapper.emitted('submit')?.[0]?.[0] as Record<string, unknown>
    expect(payload).toMatchObject({
      name: 'Novo Ativo',
      code: 'NOVO-1',
      line: 'line-1',
      operational_status: 'operando',
    })
  })

  it('exibe a mensagem de erro devolvida pelo backend', async () => {
    const wrapper = mount(InventoryFormDialog, {
      props: {
        visible: true,
        kind: 'line',
        node: null,
        context: { departmentId: 'dept-1' },
        error: 'código: Já existe uma linha com este código neste departamento.',
      },
      global: { plugins: [PrimeVue], stubs: { teleport: true, Select: SelectStub, Dialog: DialogStub } },
    })

    expect(wrapper.text()).toContain('Já existe uma linha com este código')
  })
})
