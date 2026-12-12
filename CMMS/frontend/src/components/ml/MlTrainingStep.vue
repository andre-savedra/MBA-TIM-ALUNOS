<script setup lang="ts">
import { computed } from 'vue'
import Button from 'primevue/button'
import Chart from 'primevue/chart'
import InputNumber from 'primevue/inputnumber'
import InputText from 'primevue/inputtext'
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
import type { MlModel } from '@/api/ml'
import { formatDateTime, formatTime } from './series'

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Tooltip, Legend)

const props = defineProps<{
  model: MlModel | null
  training: boolean
  error: string
  canManage: boolean
  name: string
  persistence: number
  maxGap: number
  selectedCount: number
  normalCount: number
  blockers: string
}>()

const emit = defineEmits<{
  'update:name': [value: string]
  'update:persistence': [value: number]
  'update:maxGap': [value: number]
  train: []
  deploy: []
}>()

const nameModel = computed({
  get: () => props.name,
  set: (value: string) => emit('update:name', value),
})

const persistenceModel = computed({
  get: () => props.persistence,
  set: (value: number | null) => emit('update:persistence', Number(value) || 1),
})

const maxGapModel = computed({
  get: () => props.maxGap,
  set: (value: number | null) => emit('update:maxGap', Number(value) || 1),
})

const canTrain = computed(
  () =>
    props.canManage &&
    !props.training &&
    props.selectedCount > 0 &&
    props.normalCount >= 20,
)

const metrics = computed(() => props.model?.metrics ?? null)

const chartData = computed<ChartData<'line', Array<number | null>>>(() => {
  const scores = metrics.value?.scores ?? []
  const threshold = metrics.value?.threshold ?? 0
  const labels = scores.map((point) => formatTime(point.t))

  const datasets: ChartDataset<'line', Array<number | null>>[] = [
    {
      label: 'Score',
      data: scores.map((point) => point.score),
      borderColor: '#0f766e',
      backgroundColor: 'rgba(15, 118, 110, 0.12)',
      tension: 0.2,
      spanGaps: true,
      pointRadius: scores.map((point) => (point.anomaly ? 4 : 1)),
      pointBackgroundColor: scores.map((point) => (point.anomaly ? '#dc2626' : '#0f766e')),
      pointHitRadius: 10,
    },
    {
      label: 'Limiar',
      data: scores.map(() => threshold),
      borderColor: '#d97706',
      backgroundColor: '#d97706',
      borderDash: [6, 4],
      pointRadius: 0,
      tension: 0,
    },
    {
      label: 'Falhas marcadas',
      data: scores.map((point) => (point.marked ? point.score : null)),
      borderColor: '#dc2626',
      backgroundColor: '#dc2626',
      pointBackgroundColor: '#dc2626',
      pointStyle: 'triangle',
      pointRadius: 6,
      showLine: false,
      spanGaps: false,
    },
  ]

  return { labels, datasets }
})

const chartOptions = {
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  interaction: { mode: 'index' as const, intersect: false },
  plugins: { legend: { display: true, labels: { boxWidth: 12 } } },
  scales: {
    x: { ticks: { maxTicksLimit: 10 } },
    y: { beginAtZero: true },
  },
}

function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return value.toLocaleString('pt-BR', { maximumFractionDigits: 2 })
}

function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return `${(value * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%`
}
</script>

<template>
  <section class="card" data-test="step-training">
    <div class="card-title">
      <div>
        <h3>3 · Treino</h3>
        <span class="hint">
          O detector aprende o comportamento normal das variáveis e sinaliza desvios
          persistentes.
        </span>
      </div>
      <span class="badge" :class="model ? 'ontime' : 'neutral'">
        {{ model ? 'Modelo treinado' : 'Aguardando treino' }}
      </span>
    </div>

    <div class="filters-grid grid-3">
      <div class="field">
        <label for="ml-model-name">Nome do modelo</label>
        <InputText
          id="ml-model-name"
          v-model="nameModel"
          data-test="model-name"
          :disabled="!canManage"
          placeholder="Detector do ativo"
        />
      </div>
      <div class="field">
        <label for="ml-persistence">Persistência (N)</label>
        <InputNumber
          id="ml-persistence"
          v-model="persistenceModel"
          data-test="persistence"
          :min="1"
          :max="100"
          show-buttons
          :disabled="!canManage"
        />
        <small class="muted">Leituras anômalas consecutivas para abrir uma ordem.</small>
      </div>
      <div class="field">
        <label for="ml-max-gap">Lacuna máxima (min)</label>
        <InputNumber
          id="ml-max-gap"
          v-model="maxGapModel"
          data-test="max-gap"
          :min="1"
          :max="1440"
          show-buttons
          :disabled="!canManage"
        />
        <small class="muted">Acima disso a série é considerada descontínua.</small>
      </div>
    </div>

    <div class="flex gap-2 align-center flex-wrap mt-4">
      <Button
        label="Treinar"
        icon="pi pi-cog"
        data-test="train"
        :loading="training"
        :disabled="!canTrain"
        @click="emit('train')"
      />
      <Button
        v-if="model"
        label="Ir para implantação"
        icon="pi pi-arrow-right"
        icon-pos="right"
        outlined
        data-test="go-deploy"
        @click="emit('deploy')"
      />
      <span class="hint muted">
        {{ selectedCount }} variável(is) marcada(s) · {{ normalCount }} leitura(s) normal(is)
        estimada(s)
      </span>
    </div>

    <div v-if="blockers" class="alert warning mt-2" data-test="train-blockers">{{ blockers }}</div>
    <div v-if="error" class="alert error mt-2" data-test="train-error">{{ error }}</div>

    <template v-if="model && metrics">
      <div class="stat-grid mt-4">
        <div class="stat-card" data-test="metric-threshold">
          <div class="stat-icon"><i class="pi pi-percentage"></i></div>
          <div>
            <div class="stat-value">{{ formatNumber(metrics.threshold) }}</div>
            <div class="stat-label">Limiar de anomalia</div>
          </div>
        </div>
        <div class="stat-card" data-test="metric-failures">
          <div class="stat-icon danger"><i class="pi pi-exclamation-triangle"></i></div>
          <div>
            <div class="stat-value">
              {{ metrics.failures_detected }}/{{ metrics.failures_marked }}
            </div>
            <div class="stat-label">Falhas detectadas</div>
          </div>
        </div>
        <div class="stat-card" data-test="metric-false-alarms">
          <div class="stat-icon warning"><i class="pi pi-bell"></i></div>
          <div>
            <div class="stat-value">
              {{ metrics.false_alarms }} <small>({{ formatPercent(metrics.false_alarm_rate) }})</small>
            </div>
            <div class="stat-label">Falsos alarmes</div>
          </div>
        </div>
        <div class="stat-card" data-test="metric-orders">
          <div class="stat-icon success"><i class="pi pi-clipboard"></i></div>
          <div>
            <div class="stat-value">{{ metrics.historical_orders }}</div>
            <div class="stat-label">Ordens que o histórico abriria</div>
          </div>
        </div>
      </div>

      <div v-if="metrics.warning" class="alert warning mt-2" data-test="metrics-warning">
        {{ metrics.warning }}
      </div>
      <div v-if="metrics.discarded.length" class="alert info mt-2" data-test="metrics-discarded">
        <strong>Variáveis descartadas no treino:</strong>
        <ul style="margin: 6px 0 0; padding-left: 18px">
          <li v-for="item in metrics.discarded" :key="item.name">
            {{ item.name }} — {{ item.reason }}
          </li>
        </ul>
      </div>

      <div class="card-title mt-4">
        <h3 style="font-size: 0.92rem">Score por leitura</h3>
        <span class="hint">
          {{ metrics.readings }} leitura(s) · {{ metrics.normal }} normal(is) · período
          {{ formatDateTime(metrics.period.start) }} a {{ formatDateTime(metrics.period.end) }}
        </span>
      </div>
      <div v-if="metrics.scores.length" style="height: 320px">
        <Chart type="line" :data="chartData" :options="chartOptions" data-test="score-chart" />
      </div>
      <EmptyState v-else message="O treino não retornou pontos de score." icon="pi pi-chart-line" />

      <p v-if="metrics.reason" class="hint muted" style="margin: 8px 0 0">{{ metrics.reason }}</p>

      <div class="alert info mt-4">
        <strong>Método rms-z-v1.</strong> Para cada variável calculamos
        <code>z = (x − média) / desvio</code>. O score da leitura é a raiz da média dos z²
        (RMS). A leitura é considerada anômala quando o score é maior ou igual ao limiar e a
        ordem de manutenção é aberta após {{ model?.persistence }} leitura(s) anômala(s)
        consecutiva(s).
      </div>
    </template>
  </section>
</template>
