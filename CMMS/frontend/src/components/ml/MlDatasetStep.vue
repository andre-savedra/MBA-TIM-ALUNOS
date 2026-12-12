<script setup lang="ts">
import { computed, ref } from 'vue'
import Button from 'primevue/button'
import Select from 'primevue/select'

import EmptyState from '@/components/EmptyState.vue'
import type { MlDataset, MlOrigin } from '@/api/ml'
import type { MlAssetOption } from './types'

const props = defineProps<{
  assetOptions: MlAssetOption[]
  selectedAsset: string
  origin: MlOrigin
  startDate: string
  endDate: string
  file: File | null
  dataset: MlDataset | null
  loadingSources: boolean
  loading: boolean
  error: string
  canLoad: boolean
  noSources: boolean
}>()

const emit = defineEmits<{
  'update:selectedAsset': [value: string]
  'update:origin': [value: MlOrigin]
  'update:startDate': [value: string]
  'update:endDate': [value: string]
  'update:file': [value: File | null]
  load: []
}>()

const MAX_BYTES = 25 * 1024 * 1024
const fileError = ref('')

const displayError = computed(() => fileError.value || props.error)
const fileName = computed(() => props.file?.name ?? '')

function onStartDate(event: Event): void {
  emit('update:startDate', (event.target as HTMLInputElement).value)
}

function onEndDate(event: Event): void {
  emit('update:endDate', (event.target as HTMLInputElement).value)
}

function onOrigin(value: string): void {
  emit('update:origin', value === 'import' ? 'import' : 'history')
}

function onFileChange(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0] ?? null
  fileError.value = ''
  if (file && file.size > MAX_BYTES) {
    fileError.value = 'O arquivo excede o limite de 25 MB.'
    emit('update:file', null)
    input.value = ''
    return
  }
  emit('update:file', file)
}
</script>

<template>
  <section class="card mt-4" data-test="step-data">
    <div class="card-title">
      <div>
        <h3>1 · Dados</h3>
        <span class="hint">
          Carregue o histórico do ativo ou importe um arquivo JSON de leituras.
        </span>
      </div>
      <span v-if="dataset" class="badge ontime">{{ dataset.count }} leitura(s) carregada(s)</span>
    </div>

    <div v-if="noSources && origin === 'history'" class="alert error" data-test="no-sources">
      Nenhum ativo com fonte MQTT cadastrada. Cadastre uma fonte em Dados de produção antes de
      treinar. Você também pode importar um arquivo JSON de leituras.
    </div>

    <div class="filters-grid grid-3 mt-2">
      <div class="field">
        <label for="ml-asset">Ativo</label>
        <Select
          id="ml-asset"
          :model-value="selectedAsset"
          :options="assetOptions"
          option-label="label"
          option-value="value"
          placeholder="Selecione um ativo"
          data-test="asset-select"
          :disabled="assetOptions.length === 0"
          @update:model-value="emit('update:selectedAsset', $event)"
        />
        <small class="muted">Apenas ativos com fonte MQTT cadastrada.</small>
      </div>
      <div class="field">
        <label>Origem dos dados</label>
        <div class="ml-radio-group">
          <label class="ml-radio">
            <input
              type="radio"
              name="ml-origin"
              value="history"
              data-test="origin-history"
              :checked="origin === 'history'"
              @change="onOrigin('history')"
            />
            Histórico do ativo
          </label>
          <label class="ml-radio">
            <input
              type="radio"
              name="ml-origin"
              value="import"
              data-test="origin-import"
              :checked="origin === 'import'"
              @change="onOrigin('import')"
            />
            Importar JSON
          </label>
        </div>
      </div>
    </div>

    <div v-if="origin === 'history'" class="filters-grid grid-2 mt-4">
      <div class="field">
        <label for="ml-start">Data inicial</label>
        <input
          id="ml-start"
          type="date"
          class="p-inputtext"
          data-test="start-date"
          :value="startDate"
          @input="onStartDate"
        />
      </div>
      <div class="field">
        <label for="ml-end">Data final</label>
        <input
          id="ml-end"
          type="date"
          class="p-inputtext"
          data-test="end-date"
          :value="endDate"
          @input="onEndDate"
        />
      </div>
    </div>

    <div v-else class="field mt-4">
      <label for="ml-file">Arquivo JSON (até 25 MB)</label>
      <input
        id="ml-file"
        type="file"
        accept=".json,application/json"
        class="p-inputtext"
        data-test="file-input"
        @change="onFileChange"
      />
      <small class="muted">
        {{
          fileName
            ? `Selecionado: ${fileName}`
            : 'O arquivo não é persistido, apenas usado neste treino.'
        }}
      </small>
    </div>

    <div v-if="displayError" class="alert error mt-2" data-test="dataset-error">
      {{ displayError }}
    </div>

    <div class="flex gap-2 align-center flex-wrap mt-4">
      <Button
        label="Carregar dados"
        icon="pi pi-cloud-download"
        :loading="loading"
        :disabled="!canLoad"
        data-test="load-data"
        @click="emit('load')"
      />
      <span v-if="loadingSources" class="hint muted">
        <i class="pi pi-spin pi-spinner"></i> Carregando ativos…
      </span>
      <span v-else class="hint muted">
        As leituras carregadas não são persistidas; o treino usa exatamente o que foi carregado.
      </span>
    </div>

    <EmptyState
      v-if="noSources"
      message="Nenhum ativo com fonte MQTT cadastrada."
      hint="Cadastre uma fonte em Dados de produção ou importe um JSON para treinar."
      icon="pi pi-wifi"
    />
  </section>
</template>

<style scoped>
.ml-radio-group {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}

.ml-radio {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 0.85rem;
}
</style>
