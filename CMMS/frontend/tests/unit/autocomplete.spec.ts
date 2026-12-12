import { afterEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import AutocompleteInput from '@/components/AutocompleteInput.vue'

const items = [
  {
    id: '1',
    name: 'Compressor Principal',
    code: 'COMP-01',
    label: 'Unidade / Linha / Compressor Principal',
    path: '/u/l/a1/',
  },
  {
    id: '2',
    name: 'Compressor Reserva',
    code: 'COMP-02',
    label: 'Unidade / Linha / Compressor Reserva',
    path: '/u/l/a2/',
  },
]

function mountAutocomplete(search = vi.fn().mockResolvedValue(items)) {
  return {
    search,
    wrapper: mount(AutocompleteInput, {
      props: { modelValue: null, search },
    }),
  }
}

describe('AutocompleteInput', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('não busca abaixo do mínimo de três caracteres', async () => {
    vi.useFakeTimers()
    const { wrapper, search } = mountAutocomplete()

    await wrapper.find('input').setValue('Co')
    vi.advanceTimersByTime(500)
    await flushPromises()

    expect(search).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('ao menos 3 caracteres')
  })

  it('busca com debounce e permite selecionar com Enter', async () => {
    vi.useFakeTimers()
    const { wrapper, search } = mountAutocomplete()

    await wrapper.find('input').setValue('Comp')
    expect(search).not.toHaveBeenCalled()
    vi.advanceTimersByTime(300)
    await flushPromises()

    expect(search).toHaveBeenCalledWith('Comp')
    expect(wrapper.findAll('.autocomplete-option')).toHaveLength(2)

    await wrapper.find('input').trigger('keydown', { key: 'ArrowDown' })
    await wrapper.find('input').trigger('keydown', { key: 'Enter' })

    const events = wrapper.emitted('update:modelValue')
    expect(events).toBeTruthy()
    expect(events?.[0]?.[0]).toMatchObject({ id: '2', name: 'Compressor Reserva' })
    expect(wrapper.emitted('select')).toBeTruthy()
  })

  it('exibe lista vazia sem erro quando não há correspondências', async () => {
    vi.useFakeTimers()
    const { wrapper } = mountAutocomplete(vi.fn().mockResolvedValue([]))

    await wrapper.find('input').setValue('Zzz')
    vi.advanceTimersByTime(300)
    await flushPromises()

    expect(wrapper.text()).toContain('Nenhuma correspondência')
  })

  it('limpa a seleção', async () => {
    const { wrapper } = mountAutocomplete()
    await wrapper.setProps({ modelValue: items[0] })
    await wrapper.find('input').setValue('outro')

    await wrapper.find('.autocomplete-clear').trigger('mousedown')
    expect(wrapper.emitted('update:modelValue')?.at(-1)?.[0]).toBeNull()
    expect(wrapper.emitted('clear')).toBeTruthy()
  })
})
