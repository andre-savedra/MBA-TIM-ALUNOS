<script setup lang="ts">
import InputText from 'primevue/inputtext'
import Select from 'primevue/select'

import AutocompleteField, { type AutocompleteOption } from './AutocompleteField.vue'
import type { OrderFilters } from '@/api/orders'
import { searchAssets, searchLines } from '@/api/inventory'
import type { Department, PlantUnit } from '@/types/models'

defineProps<{
  filters: OrderFilters
  units: PlantUnit[]
  departments: Department[]
}>()

const emit = defineEmits<{ (event: 'change', patch: Partial<OrderFilters>): void }>()

const statusOptions = [
  { label: 'Todas as situações', value: '' },
  { label: 'Solicitada', value: 'solicitada' },
  { label: 'Aberta', value: 'aberta' },
  { label: 'Em execução', value: 'em_execucao' },
  { label: 'Encerrada', value: 'encerrada' },
  { label: 'Cancelada', value: 'cancelada' },
]

const priorityOptions = [
  { label: 'Todas as prioridades', value: '' },
  { label: 'Baixa', value: 'baixa' },
  { label: 'Média', value: 'media' },
  { label: 'Alta', value: 'alta' },
  { label: 'Crítica', value: 'critica' },
]

async function fetchAssetOptions(term: string): Promise<AutocompleteOption[]> {
  const results = await searchAssets(term)
  return results.map((asset) => ({ id: asset.id, label: asset.label, hint: asset.path_names }))
}

async function fetchLineOptions(term: string): Promise<AutocompleteOption[]> {
  const results = await searchLines(term)
  return results.map((line) => ({
    id: line.id,
    label: line.label,
    hint: `${line.plant_unit_name} · ${line.department_name}`,
  }))
}
</script>

<template>
  <div class="filters">
    <div class="field">
      <label for="filter-unit">Unidade fabril</label>
      <Select
        input-id="filter-unit"
        :model-value="filters.plant_unit ?? ''"
        :options="units"
        option-label="name"
        option-value="id"
        placeholder="Todas"
        show-clear
        @update:model-value="(value) => emit('change', { plant_unit: value || undefined, department: undefined })"
      />
    </div>

    <div class="field">
      <label for="filter-department">Departamento</label>
      <Select
        input-id="filter-department"
        :model-value="filters.department ?? ''"
        :options="departments"
        option-label="name"
        option-value="id"
        placeholder="Todos"
        show-clear
        @update:model-value="(value) => emit('change', { department: value || undefined })"
      />
    </div>

    <div class="field">
      <label for="filter-line">Linha de produção</label>
      <AutocompleteField
        input-id="filter-line"
        :model-value="filters.line ?? null"
        :search="fetchLineOptions"
        placeholder="Buscar linha…"
        @update:model-value="(value) => emit('change', { line: value ?? undefined })"
      />
    </div>

    <div class="field">
      <label for="filter-asset">Ativo</label>
      <AutocompleteField
        input-id="filter-asset"
        :model-value="filters.asset ?? null"
        :search="fetchAssetOptions"
        placeholder="Buscar ativo…"
        @update:model-value="(value) => emit('change', { asset: value ?? undefined })"
      />
    </div>

    <div class="field">
      <label for="filter-status">Situação</label>
      <Select
        input-id="filter-status"
        :model-value="filters.status ?? ''"
        :options="statusOptions"
        option-label="label"
        option-value="value"
        placeholder="Todas"
        @update:model-value="(value) => emit('change', { status: value || undefined })"
      />
    </div>

    <div class="field">
      <label for="filter-priority">Prioridade</label>
      <Select
        input-id="filter-priority"
        :model-value="filters.priority ?? ''"
        :options="priorityOptions"
        option-label="label"
        option-value="value"
        placeholder="Todas"
        @update:model-value="(value) => emit('change', { priority: value || undefined })"
      />
    </div>

    <div class="field">
      <label for="filter-search">Busca livre</label>
      <InputText
        id="filter-search"
        :model-value="filters.search ?? ''"
        placeholder="Número, assunto ou descrição"
        @update:model-value="(value) => emit('change', { search: String(value) || undefined })"
      />
    </div>
  </div>
</template>
