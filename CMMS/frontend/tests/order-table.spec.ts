import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'

import OrderTable from '@/components/OrderTable.vue'
import { makeOrder } from './fixtures'

describe('OrderTable', () => {
  it('exibe as ordens com prazo sinalizado', () => {
    const wrapper = mount(OrderTable, {
      props: {
        orders: [
          makeOrder({ id: 1, number: 'OM-00001', deadline_state: 'atrasada' }),
          makeOrder({
            id: 2,
            number: 'OM-00002',
            title: 'Motor travado',
            deadline_state: 'no_prazo',
            status: 'em_execucao',
            status_display: 'Em execução',
          }),
        ],
      },
    })

    const text = wrapper.text()
    expect(text).toContain('OM-00001')
    expect(text).toContain('Motor travado')
    expect(text).toContain('Atrasada')
    expect(text).toContain('No prazo')
    expect(wrapper.findAll('tbody tr')).toHaveLength(2)
  })

  it('mostra estado vazio quando não há ordens', () => {
    const wrapper = mount(OrderTable, { props: { orders: [] } })
    expect(wrapper.text()).toContain('Nenhuma ordem encontrada')
  })

  it('emite open ao clicar em uma linha', async () => {
    const order = makeOrder()
    const wrapper = mount(OrderTable, { props: { orders: [order] } })

    await wrapper.get('tbody tr').trigger('click')

    expect(wrapper.emitted('open')?.[0]).toEqual([order])
  })
})
