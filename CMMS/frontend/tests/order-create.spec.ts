import { beforeAll, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import PrimeVue from 'primevue/config'
import ToastService from 'primevue/toastservice'

import AutocompleteField from '@/components/AutocompleteField.vue'
import OrderCreateView from '@/views/OrderCreateView.vue'
import { useAuthStore } from '@/stores/auth'

const push = vi.fn()

vi.mock('vue-router', () => ({
  useRouter: () => ({ push }),
  useRoute: () => ({ query: {} }),
}))

vi.mock('@/api/inventory', () => ({
  searchAssets: vi.fn(async () => [
    { id: 'asset-1', code: 'AT-001', name: 'Ativo A', label: 'AT-001 - Ativo A', path_names: 'Unidade A' },
  ]),
}))

vi.mock('@/api/orders', () => ({
  createOrder: vi.fn(),
}))

import { createOrder } from '@/api/orders'

function mountView() {
  return mount(OrderCreateView, {
    global: {
      plugins: [PrimeVue, ToastService],
      stubs: { RouterLink: { template: '<a><slot /></a>' } },
    },
  })
}

describe('OrderCreateView', () => {
  beforeAll(() => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const auth = useAuthStore()
    auth.user = {
      id: 1,
      email: 'operador@cmms.test',
      first_name: 'Olga',
      last_name: 'Operadora',
      full_name: 'Olga Operadora',
      role: 'operador',
      is_active: true,
      capabilities: ['orders.create', 'orders.view'],
    }
  })

  it('valida campos obrigatórios antes de enviar', async () => {
    const wrapper = mountView()
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(wrapper.text()).toContain('Selecione o ativo')
    expect(wrapper.text()).toContain('Informe o assunto')
    expect(createOrder).not.toHaveBeenCalled()
  })

  it('envia a solicitação e navega para o detalhe', async () => {
    vi.mocked(createOrder).mockResolvedValue({ id: 42, number: 'OM-00042' } as never)

    const wrapper = mountView()
    const autocomplete = wrapper.findComponent(AutocompleteField)
    await autocomplete.vm.$emit('update:modelValue', 'asset-1')
    await wrapper.get('#title').setValue('Vazamento de óleo')
    await wrapper.get('#description').setValue('Óleo no piso junto ao compressor')
    await wrapper.get('form').trigger('submit')
    await flushPromises()

    expect(createOrder).toHaveBeenCalledWith({
      asset: 'asset-1',
      title: 'Vazamento de óleo',
      description: 'Óleo no piso junto ao compressor',
      priority: 'media',
      due_date: null,
    })
    expect(push).toHaveBeenCalledWith({ name: 'order-detail', params: { id: 42 } })
  })
})
