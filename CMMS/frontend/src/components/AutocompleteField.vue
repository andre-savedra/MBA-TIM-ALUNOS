<script setup lang="ts">
import { ref } from 'vue'

export interface AutocompleteOption {
  id: string
  label: string
  hint?: string
}

const props = withDefaults(
  defineProps<{
    modelValue: string | null
    search: (term: string) => Promise<AutocompleteOption[]>
    placeholder?: string
    minChars?: number
    inputId?: string
  }>(),
  { minChars: 3, placeholder: 'Digite ao menos 3 caracteres', inputId: undefined },
)

const emit = defineEmits<{
  (event: 'update:modelValue', value: string | null): void
  (event: 'select', value: AutocompleteOption | null): void
}>()

const term = ref('')
const options = ref<AutocompleteOption[]>([])
const open = ref(false)
const loading = ref(false)
const active = ref(-1)
let debounceTimer: number | undefined
let requestId = 0

function reset() {
  term.value = ''
  options.value = []
  open.value = false
  active.value = -1
}

function onInput(event: Event) {
  const value = (event.target as HTMLInputElement).value
  term.value = value
  window.clearTimeout(debounceTimer)

  if (value.trim().length < props.minChars) {
    options.value = []
    open.value = false
    return
  }

  open.value = true
  debounceTimer = window.setTimeout(() => {
    void runSearch(value.trim())
  }, 300)
}

async function runSearch(value: string) {
  const currentRequest = ++requestId
  loading.value = true
  try {
    const results = await props.search(value)
    if (currentRequest !== requestId) return
    options.value = results
    active.value = results.length ? 0 : -1
    open.value = true
  } finally {
    if (currentRequest === requestId) loading.value = false
  }
}

function choose(option: AutocompleteOption) {
  term.value = option.label
  options.value = []
  open.value = false
  active.value = -1
  emit('update:modelValue', option.id)
  emit('select', option)
}

function clear() {
  reset()
  emit('update:modelValue', null)
  emit('select', null)
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    open.value = false
    return
  }
  if (!open.value || options.value.length === 0) return

  if (event.key === 'ArrowDown') {
    event.preventDefault()
    active.value = Math.min(active.value + 1, options.value.length - 1)
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    active.value = Math.max(active.value - 1, 0)
  } else if (event.key === 'Enter' && active.value >= 0) {
    event.preventDefault()
    const option = options.value[active.value]
    if (option) choose(option)
  }
}
</script>

<template>
  <div class="autocomplete">
    <div class="autocomplete__control">
      <input
        :id="inputId"
        class="autocomplete__input"
        type="text"
        role="combobox"
        autocomplete="off"
        :aria-expanded="open"
        :placeholder="placeholder"
        :value="term"
        @input="onInput"
        @keydown="onKeydown"
        @blur="open = false"
      />
      <button
        v-if="term"
        type="button"
        class="autocomplete__clear"
        aria-label="Limpar seleção"
        @mousedown.prevent="clear"
      >
        ×
      </button>
    </div>

    <ul v-if="open" class="autocomplete__list" role="listbox">
      <li
        v-for="(option, index) in options"
        :key="option.id"
        class="autocomplete__option"
        :class="{ 'is-active': index === active }"
        role="option"
        :aria-selected="index === active"
        @mousedown.prevent="choose(option)"
        @mouseenter="active = index"
      >
        <span>{{ option.label }}</span>
        <small v-if="option.hint">{{ option.hint }}</small>
      </li>
      <li v-if="!loading && options.length === 0" class="autocomplete__empty">
        Nenhuma correspondência encontrada
      </li>
    </ul>
  </div>
</template>
