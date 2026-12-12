import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'

import OrderCreateView from '@/views/OrderCreateView.vue'
import { mountView } from '../helpers'
import { SelectStub } from '../stubs'

const mocks = vi.hoisted(() => ({
  createOrder: vi.fn(),
  autocompleteAssets: vi.fn(),
}))

vi.mock('@/api/orders', () => ({
  createOrder: (...args: unknown[]) => mocks.createOrder(...args),
}))

vi.mock('@/api/inventory', () => ({
  autocompleteAssets: (...args: unknown[]) => mocks.autocompleteAssets(...args),
}))

describe('Nova solicitação', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.autocompleteAssets.mockResolvedValue([
      {
        id: 'asset-1',
        name: 'Compressor',
        code: 'CMP-1',
        label: 'Unidade / Linha / Compressor',
      },
    ])
    mocks.createOrder.mockResolvedValue({
      id: 'order-1',
      number: 12,
      status: 'solicitada',
    })
  })

  it('valida campos obrigatórios antes de enviar', async () => {
    const { wrapper } = await mountView(OrderCreateView, {
      role: 'operador',
      stubs: { Select: SelectStub },
    })
    await flushPromises()

    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('Selecione o ativo afetado.')
    expect(wrapper.text()).toContain('Descreva o problema observado.')
    expect(mocks.createOrder).not.toHaveBeenCalled()
  })

  it('envia a solicitação com ativo, descrição e prioridade', async () => {
    const { wrapper, router } = await mountView(OrderCreateView, {
      role: 'operador',
      stubs: { Select: SelectStub },
    })
    await flushPromises()

    await wrapper.find('.autocomplete input').setValue('Comp')
    await new Promise((resolve) => setTimeout(resolve, 350))
    await flushPromises()
    await wrapper.find('.autocomplete-option').trigger('mousedown')
    await wrapper.find('#description').setValue('Vazamento de óleo')
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(mocks.createOrder).toHaveBeenCalledWith({
      asset: 'asset-1',
      description: 'Vazamento de óleo',
      priority: 'media',
      due_date: null,
      status: 'solicitada',
    })
    expect(router.currentRoute.value.name).toBe('order-detail')
  })

  it('não oferece abertura direta para operador', async () => {
    const { wrapper } = await mountView(OrderCreateView, {
      role: 'operador',
      stubs: { Select: SelectStub },
    })
    await flushPromises()

    expect(wrapper.text()).not.toContain('Abrir a ordem imediatamente')
  })

  it('exige prazo ao abrir ordem diretamente como analista', async () => {
    const { wrapper } = await mountView(OrderCreateView, {
      role: 'analista_manutencao',
      stubs: { Select: SelectStub },
    })
    await flushPromises()

    await wrapper.find('.autocomplete input').setValue('Comp')
    await new Promise((resolve) => setTimeout(resolve, 350))
    await flushPromises()
    await wrapper.find('.autocomplete-option').trigger('mousedown')
    await wrapper.find('#description').setValue('Falha')
    await wrapper.find('input[type="checkbox"]').setValue(true)
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('Informe o prazo da ordem.')
    expect(mocks.createOrder).not.toHaveBeenCalled()
  })
})
