import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import PrimeVue from 'primevue/config'

import AutocompleteField from '@/components/AutocompleteField.vue'

const search = vi.fn()

function mountField() {
  return mount(AutocompleteField, {
    props: {
      modelValue: null,
      search,
      placeholder: 'Buscar ativo',
      inputId: 'asset',
    },
    global: { plugins: [PrimeVue] },
  })
}

describe('AutocompleteField', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    search.mockReset()
    search.mockResolvedValue([{ id: 'asset-1', label: 'AT-001 - Ativo A', hint: 'Unidade A / Linha A' }])
  })

  it('não dispara busca com menos de três caracteres', async () => {
    const wrapper = mountField()
    const input = wrapper.get('input')

    await input.setValue('At')
    vi.advanceTimersByTime(500)
    await flushPromises()

    expect(search).not.toHaveBeenCalled()
    expect(wrapper.find('.autocomplete__list').exists()).toBe(false)
  })

  it('busca após três caracteres respeitando o debounce', async () => {
    const wrapper = mountField()
    const input = wrapper.get('input')

    await input.setValue('Ativ')
    vi.advanceTimersByTime(200)
    expect(search).not.toHaveBeenCalled()

    vi.advanceTimersByTime(200)
    await flushPromises()

    expect(search).toHaveBeenCalledWith('Ativ')
    expect(wrapper.findAll('.autocomplete__option')).toHaveLength(1)
    expect(wrapper.text()).toContain('AT-001 - Ativo A')
  })

  it('seleciona a opção com Enter e emite o id', async () => {
    const wrapper = mountField()
    const input = wrapper.get('input')

    await input.setValue('Ativo')
    vi.advanceTimersByTime(300)
    await flushPromises()

    await input.trigger('keydown', { key: 'ArrowDown' })
    await input.trigger('keydown', { key: 'Enter' })

    const emitted = wrapper.emitted('update:modelValue')
    expect(emitted).toBeTruthy()
    expect(emitted?.at(-1)).toEqual(['asset-1'])
    expect(wrapper.find('.autocomplete__list').exists()).toBe(false)
  })

  it('limpa a seleção', async () => {
    const wrapper = mountField()
    const input = wrapper.get('input')

    await input.setValue('Ativo')
    vi.advanceTimersByTime(300)
    await flushPromises()

    await wrapper.get('.autocomplete__option').trigger('mousedown')
    await wrapper.get('.autocomplete__clear').trigger('mousedown')

    expect(wrapper.emitted('update:modelValue')?.at(-1)).toEqual([null])
  })
})
