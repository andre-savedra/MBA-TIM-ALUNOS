<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'

import type { AutocompleteItem } from '@/api/types'

const props = withDefaults(
  defineProps<{
    modelValue: AutocompleteItem | null
    search: (term: string) => Promise<AutocompleteItem[]>
    placeholder?: string
    inputId?: string
    minChars?: number
    debounceMs?: number
  }>(),
  {
    placeholder: 'Digite para buscar…',
    minChars: 3,
    debounceMs: 300,
    inputId: 'autocomplete-input',
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: AutocompleteItem | null]
  select: [value: AutocompleteItem]
  clear: []
}>()

const query = ref(props.modelValue?.label ?? '')
const suggestions = ref<AutocompleteItem[]>([])
const open = ref(false)
const activeIndex = ref(-1)
const loading = ref(false)
const hint = ref('')
let timer: ReturnType<typeof setTimeout> | undefined
let requestId = 0

watch(
  () => props.modelValue,
  (value) => {
    query.value = value?.label ?? ''
  },
)

async function runSearch(term: string): Promise<void> {
  const current = ++requestId
  loading.value = true
  hint.value = ''
  try {
    const items = await props.search(term)
    if (current !== requestId) return
    suggestions.value = items
    open.value = true
    activeIndex.value = items.length > 0 ? 0 : -1
    if (items.length === 0) hint.value = 'Nenhuma correspondência encontrada.'
  } catch {
    if (current !== requestId) return
    suggestions.value = []
    hint.value = 'Não foi possível buscar agora. Tente novamente.'
  } finally {
    if (current === requestId) loading.value = false
  }
}

function onInput(event: Event): void {
  const value = (event.target as HTMLInputElement).value
  query.value = value
  if (props.modelValue) emit('update:modelValue', null)
  if (timer) clearTimeout(timer)
  const term = value.trim()
  if (term.length < props.minChars) {
    suggestions.value = []
    open.value = false
    hint.value = term.length > 0 ? `Digite ao menos ${props.minChars} caracteres.` : ''
    return
  }
  timer = setTimeout(() => void runSearch(term), props.debounceMs)
}

function select(item: AutocompleteItem): void {
  query.value = item.label
  suggestions.value = []
  open.value = false
  activeIndex.value = -1
  emit('update:modelValue', item)
  emit('select', item)
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    if (suggestions.value.length === 0) return
    open.value = true
    activeIndex.value = (activeIndex.value + 1) % suggestions.value.length
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    if (suggestions.value.length === 0) return
    activeIndex.value =
      (activeIndex.value - 1 + suggestions.value.length) % suggestions.value.length
  } else if (event.key === 'Enter') {
    if (open.value && activeIndex.value >= 0 && suggestions.value[activeIndex.value]) {
      event.preventDefault()
      select(suggestions.value[activeIndex.value])
    }
  } else if (event.key === 'Escape') {
    open.value = false
    activeIndex.value = -1
  }
}

function clear(): void {
  query.value = ''
  suggestions.value = []
  open.value = false
  hint.value = ''
  emit('update:modelValue', null)
  emit('clear')
}

function onFocus(): void {
  if (suggestions.value.length > 0) open.value = true
}

onBeforeUnmount(() => {
  if (timer) clearTimeout(timer)
})

defineExpose({ clear, suggestions })
</script>

<template>
  <div class="autocomplete">
    <div class="autocomplete-control">
      <input
        :id="inputId"
        class="p-inputtext w-full"
        type="text"
        role="combobox"
        aria-autocomplete="list"
        :aria-expanded="open"
        :placeholder="placeholder"
        :value="query"
        autocomplete="off"
        @input="onInput"
        @keydown="onKeydown"
        @focus="onFocus"
        @blur="open = false"
      />
      <i v-if="loading" class="pi pi-spin pi-spinner autocomplete-loading"></i>
      <button
        v-else-if="query"
        type="button"
        class="autocomplete-clear"
        aria-label="Limpar busca"
        @mousedown.prevent="clear"
      >
        <i class="pi pi-times"></i>
      </button>
    </div>
    <ul v-if="open && suggestions.length > 0" class="autocomplete-list" role="listbox">
      <li
        v-for="(item, index) in suggestions"
        :key="item.id"
        role="option"
        :aria-selected="index === activeIndex"
        class="autocomplete-option"
        :class="{ active: index === activeIndex }"
        @mousedown.prevent="select(item)"
        @mouseenter="activeIndex = index"
      >
        <strong>{{ item.name }}</strong>
        <small>{{ item.label }}</small>
      </li>
    </ul>
    <small v-if="hint" class="autocomplete-hint">{{ hint }}</small>
  </div>
</template>
