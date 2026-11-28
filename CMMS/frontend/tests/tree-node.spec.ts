import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import TreeNodeBranch from '@/components/TreeNodeBranch.vue'

const tree = [
  {
    id: 'unit-1',
    name: 'Unidade A',
    code: 'UA',
    type: 'plant_unit' as const,
    departments: [
      {
        id: 'dept-1',
        name: 'Departamento A',
        code: 'DA',
        type: 'department' as const,
        lines: [
          {
            id: 'line-1',
            name: 'Linha A',
            code: 'LA',
            type: 'line' as const,
            assets: [
              {
                id: 'asset-1',
                name: 'Ativo A',
                code: 'AT-001',
                type: 'asset' as const,
                status: 'operando',
                children: [
                  {
                    id: 'asset-2',
                    name: 'Subativo',
                    code: 'SUB-1',
                    type: 'asset' as const,
                    status: 'parado',
                    children: [],
                  },
                ],
              },
            ],
          },
        ],
      },
    ],
  },
]

describe('TreeNodeBranch', () => {
  it('mostra apenas o nó raiz quando recolhido', () => {
    const wrapper = mount(TreeNodeBranch, {
      props: { node: tree[0]!, expanded: new Set<string>(), selectedId: null },
    })

    expect(wrapper.text()).toContain('Unidade A')
    expect(wrapper.text()).not.toContain('Departamento A')
  })

  it('expande os filhos até os ativos aninhados', () => {
    const wrapper = mount(TreeNodeBranch, {
      props: {
        node: tree[0]!,
        expanded: new Set(['unit-1', 'dept-1', 'line-1', 'asset-1']),
        selectedId: 'asset-2',
      },
    })

    const text = wrapper.text()
    expect(text).toContain('Departamento A')
    expect(text).toContain('Linha A')
    expect(text).toContain('Ativo A')
    expect(text).toContain('Subativo')
  })

  it('emite select ao clicar no rótulo e toggle na seta', async () => {
    const wrapper = mount(TreeNodeBranch, {
      props: { node: tree[0]!, expanded: new Set(['unit-1']), selectedId: null },
    })

    await wrapper.get('.tree-node__label').trigger('click')
    expect(wrapper.emitted('select')?.[0]?.[0]).toMatchObject({ id: 'unit-1' })

    await wrapper.get('.tree-node__toggle').trigger('click')
    expect(wrapper.emitted('toggle')?.[0]).toEqual(['unit-1'])
  })
})
