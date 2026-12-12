<script setup lang="ts">
import { ref, watch } from 'vue'
import Button from 'primevue/button'
import Dialog from 'primevue/dialog'
import Select from 'primevue/select'

import AutocompleteInput from '@/components/AutocompleteInput.vue'
import { autocompleteAssets, autocompleteLines } from '@/api/inventory'
import type { AutocompleteItem, InventoryTreeNode } from '@/api/types'

const props = defineProps<{
  visible: boolean
  asset: InventoryTreeNode | null
  saving?: boolean
  error?: string
}>()

const emit = defineEmits<{
  'update:visible': [value: boolean]
  submit: [payload: { parent: string | null; line: string | null }]
}>()

const mode = ref<'parent' | 'line'>('parent')
const parent = ref<AutocompleteItem | null>(null)
const line = ref<AutocompleteItem | null>(null)
const localError = ref('')

const modeOptions = [
  { label: 'Mover para outro ativo', value: 'parent' },
  { label: 'Mover para a raiz de uma linha', value: 'line' },
]

watch(
  () => props.visible,
  (visible) => {
    if (visible) {
      mode.value = 'parent'
      parent.value = null
      line.value = null
      localError.value = ''
    }
  },
)

function close(): void {
  emit('update:visible', false)
}

function submit(): void {
  localError.value = ''
  if (mode.value === 'parent' && !parent.value) {
    localError.value = 'Selecione o ativo de destino.'
    return
  }
  if (mode.value === 'line' && !line.value) {
    localError.value = 'Selecione a linha de destino.'
    return
  }
  emit('submit', {
    parent: mode.value === 'parent' ? (parent.value?.id ?? null) : null,
    line: mode.value === 'line' ? (line.value?.id ?? null) : null,
  })
}
</script>

<template>
  <Dialog
    :visible="visible"
    header="Mover ativo"
    modal
    :style="{ width: '520px' }"
    @update:visible="emit('update:visible', $event)"
  >
    <div class="dialog-form">
      <p class="muted" style="margin: 0">
        Movendo <strong>{{ asset?.name }}</strong>. A subárvore é movida junto e o limite de cinco
        níveis é validado pelo servidor.
      </p>
      <div class="field">
        <label for="move-mode">Destino</label>
        <Select
          id="move-mode"
          v-model="mode"
          :options="modeOptions"
          option-label="label"
          option-value="value"
        />
      </div>
      <div v-if="mode === 'parent'" class="field">
        <label for="move-parent">Novo ativo pai</label>
        <AutocompleteInput
          id="move-parent"
          v-model="parent"
          :search="autocompleteAssets"
          input-id="move-parent"
          placeholder="Buscar ativo de destino"
        />
      </div>
      <div v-else class="field">
        <label for="move-line">Linha de destino</label>
        <AutocompleteInput
          id="move-line"
          v-model="line"
          :search="autocompleteLines"
          input-id="move-line"
          placeholder="Buscar linha de destino"
        />
      </div>
      <div v-if="localError || error" class="alert error">{{ localError || error }}</div>
      <div class="flex gap-2">
        <Button label="Mover" icon="pi pi-arrows-alt" :loading="saving" @click="submit" />
        <Button label="Cancelar" text @click="close" />
      </div>
    </div>
  </Dialog>
</template>
