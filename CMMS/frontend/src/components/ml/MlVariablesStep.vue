<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import Button from 'primevue/button'
import Chart from 'primevue/chart'
import Checkbox from 'primevue/checkbox'
import {
  CategoryScale,
  Chart as ChartJS,
  Legend,
  LineElement,
  LinearScale,
  PointElement,
  Tooltip,
  type ChartData,
  type ChartDataset,
} from 'chart.js'

import EmptyState from '@/components/EmptyState.vue'
import type { MlDataset } from '@/api/ml'
import {
  formatTime,
  groupedNumericVariables,
  seriesFor,
  variableLabel,
  zSeries,
} from './series'

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Tooltip, Legend)

const props = defineProps<{
  dataset: MlDataset
  selected: string[]
  marks: string[]
  markMode: 'point' | 'range'
  sameScale: boolean
}>()

const emit = defineEmits<{
  'update:selected': [value: string[]]
  'update:marks': [value: string[]]
  'update:markMode': [value: 'point' | 'range']
  'update:sameScale': [value: boolean]
}>()

const PALETTE = ['#0f766e', '#2563eb', '#d97706', '#7c3aed', '#0891b2', '#be123c']
const rangeStart = ref<number | null>(null)

const groups = computed(() => groupedNumericVariables(props.dataset.variables))
const marksSet = computed(() => new Set(props.marks))
const numericCount = computed(
  () => props.dataset.variables.filter((variable) => variable.numeric).length,
)

function valuesFor(variable: string): Array<number | null> {
  return props.sameScale
    ? zSeries(props.dataset.readings, variable)
    : seriesFor(props.dataset.readings, variable)
}

const chartData = computed<ChartData<'line', Array<number | null>>>(() => {
  const readings = props.dataset.readings
  const labels = readings.map((reading) => formatTime(reading.t))
  const datasets: ChartDataset<'line', Array<number | null>>[] = props.selected.map(
    (name, index) => ({
      label: variableLabel(props.dataset, name),
      data: valuesFor(name),
      borderColor: PALETTE[index % PALETTE.length],
      backgroundColor: PALETTE[index % PALETTE.length],
      tension: 0.2,
      spanGaps: false,
      pointRadius: readings.length > 200 ? 0 : 2,
      pointHitRadius: 10,
    }),
  )

  if (props.marks.length > 0 && readings.length > 0) {
    const reference = props.selected[0]
    const base = reference
      ? valuesFor(reference)
      : readings.map(() => 0 as number | null)
    datasets.push({
      label: 'Falhas marcadas',
      data: readings.map((reading, index) =>
        marksSet.value.has(reading.t) ? (base[index] ?? 0) : null,
      ),
      borderColor: '#dc2626',
      backgroundColor: '#dc2626',
      pointBackgroundColor: '#dc2626',
      pointBorderColor: '#dc2626',
      pointStyle: 'triangle',
      pointRadius: 6,
      pointHoverRadius: 7,
      showLine: false,
      spanGaps: false,
    })
  }

  return { labels, datasets }
})

type ClickElements = Array<{ index?: number }>

function handleChartClick(
  event: unknown,
  elements?: ClickElements,
): void {
  const fallback =
    typeof event === 'object' && event !== null && 'elements' in event
      ? (event as { elements?: ClickElements }).elements
      : undefined
  applyIndex((elements ?? fallback ?? [])[0]?.index)
}

function applyIndex(index: number | undefined): void {
  if (index === undefined || index === null) return
  const reading = props.dataset.readings[index]
  if (!reading) return
  if (props.markMode === 'range') {
    if (rangeStart.value === null) {
      rangeStart.value = index
      return
    }
    const from = Math.min(rangeStart.value, index)
    const to = Math.max(rangeStart.value, index)
    const next = new Set(props.marks)
    for (const item of props.dataset.readings.slice(from, to + 1)) next.add(item.t)
    emit('update:marks', [...next])
    rangeStart.value = null
    return
  }
  const next = new Set(props.marks)
  if (next.has(reading.t)) next.delete(reading.t)
  else next.add(reading.t)
  emit('update:marks', [...next])
}

const chartOptions = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: 'index' as const, intersect: false },
  plugins: { legend: { display: true, labels: { boxWidth: 12 } } },
  scales: {
    x: { ticks: { maxTicksLimit: 10 } },
    y: {
      beginAtZero: false,
      title: {
        display: props.sameScale,
        text: 'z-score',
      },
    },
  },
  onClick: handleChartClick,
}))

function toggle(name: string, value: boolean | undefined): void {
  const next = new Set(props.selected)
  if (value) next.add(name)
  else next.delete(name)
  emit('update:selected', [...next])
}

function selectAll(): void {
  emit(
    'update:selected',
    props.dataset.variables.filter((variable) => variable.numeric).map((variable) => variable.name),
  )
}

function clearSelection(): void {
  emit('update:selected', [])
}

function clearMarks(): void {
  rangeStart.value = null
  emit('update:marks', [])
}

function setMode(mode: 'point' | 'range'): void {
  rangeStart.value = null
  emit('update:markMode', mode)
}

watch(
  () => [props.dataset, props.markMode],
  () => {
    rangeStart.value = null
  },
)
</script>

<template>
  <section class="card" data-test="step-variables">
    <div class="card-title">
      <div>
        <h3>2 · Variáveis e falhas</h3>
        <span class="hint">
          Escolha as variáveis numéricas e marque no gráfico os instantes de falha conhecidos.
        </span>
      </div>
      <div class="flex gap-2 align-center flex-wrap">
        <Button label="Selecionar todas" size="small" text data-test="select-all" @click="selectAll" />
        <Button label="Limpar" size="small" text data-test="clear-selection" @click="clearSelection" />
        <span class="badge neutral">{{ selected.length }} selecionada(s)</span>
      </div>
    </div>

    <div class="detail-grid">
      <div>
        <div class="card-title">
          <h3 style="font-size: 0.92rem">Variáveis numéricas</h3>
          <span class="hint">{{ numericCount }} disponível(is)</span>
        </div>
        <div v-for="group in groups" :key="group.name" class="mt-2">
          <div class="hint muted" style="font-weight: 600">{{ group.name }}</div>
          <div class="ml-variable-list">
            <label
              v-for="variable in group.items"
              :key="variable.name"
              class="ml-variable"
              :data-test="`var-${variable.name}`"
            >
              <Checkbox
                binary
                :model-value="selected.includes(variable.name)"
                @update:model-value="toggle(variable.name, $event)"
              />
              <span class="ml-variable-label">{{ variable.label }}</span>
              <small class="muted">{{ variable.count }} leitura(s)</small>
            </label>
          </div>
        </div>
        <EmptyState
          v-if="groups.length === 0"
          message="Nenhuma variável numérica foi identificada nas leituras carregadas."
          icon="pi pi-sliders-h"
        />
      </div>

      <aside>
        <div class="card-title">
          <h3 style="font-size: 0.92rem">Séries no tempo</h3>
          <div class="flex gap-2 align-center flex-wrap">
            <span class="badge" :class="marks.length ? 'overdue' : 'neutral'" data-test="marks-count">
              {{ marks.length }} falha(s) marcada(s)
            </span>
          </div>
        </div>

        <label class="ml-variable" style="border: 0; padding: 0">
          <Checkbox
            binary
            data-test="same-scale"
            :model-value="sameScale"
            @update:model-value="emit('update:sameScale', Boolean($event))"
          />
          <span class="ml-variable-label">Mesma escala (z)</span>
          <small class="muted">Normaliza cada série pelo z-score</small>
        </label>

        <div class="flex gap-2 align-center flex-wrap mt-2">
          <Button
            label="Marcar ponto"
            size="small"
            :outlined="markMode !== 'point'"
            data-test="mode-point"
            @click="setMode('point')"
          />
          <Button
            label="Marcar intervalo"
            size="small"
            :outlined="markMode !== 'range'"
            data-test="mode-range"
            @click="setMode('range')"
          />
          <Button
            label="Limpar marcações"
            size="small"
            text
            :disabled="marks.length === 0"
            data-test="clear-marks"
            @click="clearMarks"
          />
        </div>

        <div v-if="markMode === 'range'" class="alert info mt-2" data-test="range-hint">
          {{ rangeStart === null ? 'Clique no ponto inicial do intervalo.' : 'Clique no ponto final do intervalo.' }}
        </div>

        <div v-if="selected.length === 0" class="mt-2">
          <EmptyState
            message="Selecione ao menos uma variável para visualizar o gráfico."
            icon="pi pi-chart-line"
          />
        </div>
        <div v-else-if="dataset.readings.length === 0" class="mt-2">
          <EmptyState message="Nenhuma leitura carregada para este ativo." icon="pi pi-inbox" />
        </div>
        <div v-else style="height: 340px" class="mt-2">
          <Chart type="line" :data="chartData" :options="chartOptions" data-test="variables-chart" />
        </div>

        <p class="hint muted" style="margin: 8px 0 0">
          Clique no gráfico para marcar o instante mais próximo da leitura. As marcações aparecem
          como triângulos vermelhos.
        </p>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.ml-variable-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 4px;
}

.ml-variable {
  display: flex;
  align-items: center;
  gap: 8px;
  border: 1px solid var(--cmms-border);
  border-radius: 10px;
  padding: 7px 10px;
  font-size: 0.84rem;
  cursor: pointer;
}

.ml-variable:hover {
  border-color: var(--cmms-primary);
  background: #f0fdfa;
}

.ml-variable-label {
  flex: 1;
  min-width: 0;
}
</style>
