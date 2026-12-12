<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Button from 'primevue/button'
import Chart from 'primevue/chart'
import Checkbox from 'primevue/checkbox'
import InputNumber from 'primevue/inputnumber'
import Select from 'primevue/select'
import {
  CategoryScale,
  Chart as ChartJS,
  Legend,
  LineElement,
  LinearScale,
  PointElement,
  Tooltip,
  type ChartEvent,
  type Chart as ChartInstance,
} from 'chart.js'

import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import { apiErrorMessage } from '@/api/http'
import {
  deployModel,
  downloadEdgePackage,
  fetchModel,
  fetchModelEvents,
  fetchSourceDataset,
  importDataset,
  listModels,
  trainModel,
} from '@/api/ml'
import { fetchSourcesGrouped } from '@/api/telemetry'
import type { MlDataset, MlEvent, MlModel, MlScore, TelemetrySource } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { useNotificationsStore } from '@/stores/notifications'

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Tooltip, Legend)

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const notifications = useNotificationsStore()
const canManage = computed(() => auth.can('telemetry.manage'))

const PALETTE = ['#0f766e', '#2563eb', '#9333ea', '#ea580c', '#0891b2', '#65a30d', '#db2777', '#475569']

// ------------------------------------------------------------------ fontes
const sources = ref<TelemetrySource[]>([])
const sourcesLoaded = ref(false)
const sourceId = ref<string>('')
const source = computed(() => sources.value.find((item) => item.id === sourceId.value) ?? null)

// ------------------------------------------------------------------ dados
const origin = ref<'historico' | 'importado'>('historico')
const start = ref('')
const end = ref('')
const fileName = ref('')
const loadingData = ref(false)
const dataError = ref('')
const dataset = ref<MlDataset | null>(null)
const selectedVars = ref<string[]>([])
const normalized = ref(true)
const markMode = ref<'ponto' | 'intervalo'>('ponto')
const marks = ref<Set<string>>(new Set())
const rangeStart = ref<number | null>(null)

// ------------------------------------------------------------------ treino
const modelName = ref('')
const persistence = ref(3)
const training = ref(false)
const trainError = ref('')
const scores = ref<MlScore[]>([])

// ---------------------------------------------------------------- implantação
const models = ref<MlModel[]>([])
const model = ref<MlModel | null>(null)
const events = ref<MlEvent[]>([])
const target = ref<'background' | 'edge'>('background')
const edgeBroker = ref('mqtt://127.0.0.1:1883')
const edgeTopic = ref('')
const edgeSystem = ref<'windows' | 'mac'>('windows')
const deploying = ref(false)
let statusTimer: ReturnType<typeof setInterval> | undefined

const systemOptions = [
  { label: 'Windows', value: 'windows' },
  { label: 'Mac (Intel ou Apple Silicon)', value: 'mac' },
]

// ------------------------------------------------------------- utilitários
function short(name: string): string {
  return name.slice(name.lastIndexOf('.') + 1)
}

function groupTitle(group: string): string {
  if (!group) return 'Raiz da mensagem'
  return group.split('.').join(' › ').replace(/\[\]/g, '[ ]')
}

function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  return new Date(value).toLocaleString('pt-BR')
}

function shortTime(value: string): string {
  return new Date(value).toLocaleString('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

const readings = computed(() => dataset.value?.readings ?? [])

const variableGroups = computed(() => {
  const groups = new Map<string, Array<{ name: string; label: string; count: number }>>()
  for (const item of dataset.value?.variables ?? []) {
    const list = groups.get(item.group) ?? []
    list.push({ name: item.name, label: item.label, count: item.count })
    groups.set(item.group, list)
  }
  return [...groups.entries()]
    .sort(([a], [b]) => b.length - a.length)
    .map(([group, items]) => ({ group, title: groupTitle(group), items }))
})

// Média e desvio de cada variável: só para desenhar as séries na mesma escala.
const variableStats = computed(() => {
  const stats: Record<string, { mean: number; std: number }> = {}
  for (const name of selectedVars.value) {
    const values = readings.value
      .map((row) => row.v[name])
      .filter((value): value is number => typeof value === 'number')
    const mean = values.reduce((sum, value) => sum + value, 0) / Math.max(1, values.length)
    const variance =
      values.reduce((sum, value) => sum + (value - mean) ** 2, 0) / Math.max(1, values.length - 1)
    stats[name] = { mean, std: Math.sqrt(variance) || 1 }
  }
  return stats
})

function plotted(name: string, value: number | undefined): number | null {
  if (typeof value !== 'number') return null
  if (!normalized.value) return value
  const stat = variableStats.value[name]
  return stat ? (value - stat.mean) / stat.std : value
}

// ------------------------------------------------------------------ gráficos
const dataChart = computed(() => {
  const rows = readings.value
  const first = selectedVars.value[0]
  const datasets: Array<Record<string, unknown>> = selectedVars.value.map((name, index) => ({
    label: short(name),
    data: rows.map((row) => plotted(name, row.v[name])),
    borderColor: PALETTE[index % PALETTE.length],
    backgroundColor: PALETTE[index % PALETTE.length],
    borderWidth: 1.4,
    pointRadius: 0,
    pointHoverRadius: 3,
    tension: 0.15,
    spanGaps: true,
  }))
  if (first) {
    datasets.unshift({
      label: 'Falha marcada',
      data: rows.map((row) => (marks.value.has(row.t) ? plotted(first, row.v[first]) : null)),
      showLine: false,
      pointRadius: 6,
      pointHoverRadius: 7,
      pointStyle: 'triangle',
      borderColor: '#b91c1c',
      backgroundColor: '#dc2626',
    })
  }
  return { labels: rows.map((row) => shortTime(row.t)), datasets }
})

function onChartClick(event: ChartEvent, _elements: unknown, chart: ChartInstance): void {
  if (!canManage.value || !event.native) return
  const hits = chart.getElementsAtEventForMode(
    event.native,
    'index',
    { intersect: false },
    false,
  )
  if (!hits.length) return
  toggleMark(hits[0].index)
}

function toggleMark(index: number): void {
  const row = readings.value[index]
  if (!row) return
  const next = new Set(marks.value)
  if (markMode.value === 'intervalo') {
    if (rangeStart.value === null) {
      rangeStart.value = index
      next.add(row.t)
    } else {
      const [from, to] = [Math.min(rangeStart.value, index), Math.max(rangeStart.value, index)]
      for (let i = from; i <= to; i += 1) next.add(readings.value[i].t)
      rangeStart.value = null
    }
  } else if (next.has(row.t)) {
    next.delete(row.t)
  } else {
    next.add(row.t)
  }
  marks.value = next
}

function clearMarks(): void {
  marks.value = new Set()
  rangeStart.value = null
}

const dataChartOptions = computed(() => ({
  responsive: true,
  maintainAspectRatio: false,
  animation: false as const,
  interaction: { mode: 'index' as const, intersect: false },
  onClick: onChartClick,
  plugins: {
    legend: { display: true, labels: { boxWidth: 12, font: { size: 11 } } },
    tooltip: { enabled: true },
  },
  scales: {
    x: { ticks: { maxTicksLimit: 8, font: { size: 10 } } },
    y: {
      title: { display: true, text: normalized.value ? 'desvio do normal (z)' : 'valor' },
    },
  },
}))

const scoreChart = computed(() => {
  const threshold = model.value?.params.threshold ?? 0
  return {
    labels: scores.value.map((row) => shortTime(row.t)),
    datasets: [
      {
        label: 'Falha marcada',
        data: scores.value.map((row) => (row.marked ? row.score : null)),
        showLine: false,
        pointRadius: 6,
        pointStyle: 'triangle',
        borderColor: '#7f1d1d',
        backgroundColor: '#7f1d1d',
      },
      {
        label: 'Leitura anômala',
        data: scores.value.map((row) => (row.anomaly ? row.score : null)),
        showLine: false,
        pointRadius: 3,
        borderColor: '#dc2626',
        backgroundColor: '#dc2626',
      },
      {
        label: 'Score',
        data: scores.value.map((row) => row.score),
        borderColor: '#0f766e',
        borderWidth: 1.4,
        pointRadius: 0,
        spanGaps: true,
      },
      {
        label: `Limiar (${threshold})`,
        data: scores.value.map(() => threshold),
        borderColor: '#dc2626',
        borderDash: [6, 5],
        borderWidth: 1.5,
        pointRadius: 0,
      },
    ],
  }
})

const scoreChartOptions = {
  responsive: true,
  maintainAspectRatio: false,
  animation: false as const,
  interaction: { mode: 'index' as const, intersect: false },
  plugins: { legend: { display: true, labels: { boxWidth: 12, font: { size: 11 } } } },
  scales: { x: { ticks: { maxTicksLimit: 8, font: { size: 10 } } }, y: { beginAtZero: true } },
}

// ------------------------------------------------------------------ ações
async function loadSources(): Promise<void> {
  try {
    const grouped = await fetchSourcesGrouped()
    sources.value = [...grouped.connected, ...grouped.disconnected]
    const wanted = String(route.query.source ?? '')
    sourceId.value = sources.value.some((item) => item.id === wanted)
      ? wanted
      : (sources.value[0]?.id ?? '')
  } catch (error) {
    notifications.error('Falha ao carregar os ativos', apiErrorMessage(error))
  } finally {
    sourcesLoaded.value = true
  }
}

function applyDataset(data: MlDataset): void {
  dataset.value = data
  clearMarks()
  scores.value = []
  const available = data.variables.map((item) => item.name)
  const preferred = available.filter((name) =>
    ['surfaceTemperature', 'velX', 'velY', 'velZ'].includes(short(name)),
  )
  selectedVars.value = (preferred.length ? preferred : available).slice(0, 4)
}

async function loadHistory(): Promise<void> {
  if (!sourceId.value) return
  loadingData.value = true
  dataError.value = ''
  try {
    const data = await fetchSourceDataset(sourceId.value, {
      start: start.value || undefined,
      end: end.value || undefined,
    })
    if (!data.count) {
      dataError.value = 'Nenhuma leitura numérica no período. Ajuste as datas ou importe um JSON.'
      dataset.value = null
      return
    }
    applyDataset(data)
  } catch (error) {
    dataError.value = apiErrorMessage(error)
  } finally {
    loadingData.value = false
  }
}

async function onFile(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  fileName.value = file.name
  loadingData.value = true
  dataError.value = ''
  try {
    applyDataset(await importDataset(file))
  } catch (error) {
    dataError.value = apiErrorMessage(error)
    dataset.value = null
  } finally {
    loadingData.value = false
    input.value = ''
  }
}

async function train(): Promise<void> {
  if (!dataset.value || !source.value) return
  training.value = true
  trainError.value = ''
  try {
    const keep = new Set(selectedVars.value)
    const created = await trainModel({
      name: modelName.value.trim() || `Detector ${source.value.asset_name}`,
      asset: source.value.asset,
      source: source.value.id,
      data_origin: origin.value,
      variables: selectedVars.value,
      failures: [...marks.value],
      persistence: persistence.value,
      readings: readings.value.map((row) => ({
        t: row.t,
        v: Object.fromEntries(Object.entries(row.v).filter(([key]) => keep.has(key))),
      })),
    })
    scores.value = created.scores ?? []
    model.value = created
    events.value = []
    edgeTopic.value = created.edge_topic || source.value.topic
    notifications.success('Modelo treinado', 'Revise o resultado e escolha onde ele vai rodar.')
    await loadModels()
  } catch (error) {
    trainError.value = apiErrorMessage(error)
  } finally {
    training.value = false
  }
}

async function loadModels(): Promise<void> {
  if (!source.value) {
    models.value = []
    return
  }
  try {
    models.value = await listModels({ asset: source.value.asset })
  } catch {
    models.value = []
  }
}

async function selectModel(item: MlModel): Promise<void> {
  model.value = item
  scores.value = []
  edgeBroker.value = item.edge_broker_url || 'mqtt://127.0.0.1:1883'
  edgeTopic.value = item.edge_topic || item.source_topic || ''
  if (item.deployment === 'edge' || item.deployment === 'background') target.value = item.deployment
  await refreshStatus()
}

async function refreshStatus(): Promise<void> {
  if (!model.value) return
  try {
    const [fresh, list] = await Promise.all([
      fetchModel(model.value.id),
      fetchModelEvents(model.value.id),
    ])
    model.value = { ...fresh, scores: model.value.scores }
    events.value = list
  } catch {
    /* mantém o último estado conhecido */
  }
}

async function activate(mode: 'background' | 'edge' | 'none'): Promise<void> {
  if (!model.value) return
  deploying.value = true
  try {
    model.value = await deployModel(model.value.id, {
      deployment: mode,
      persistence: persistence.value,
      edge_broker_url: edgeBroker.value,
      edge_topic: edgeTopic.value,
    })
    if (mode === 'background') {
      notifications.success('Detector ativo no CMMS', 'Cada nova mensagem do broker será avaliada.')
    } else if (mode === 'none') {
      notifications.info('Detector desativado', 'Nenhuma ordem será aberta por este modelo.')
    }
    await loadModels()
  } catch (error) {
    notifications.error('Não foi possível implantar', apiErrorMessage(error))
  } finally {
    deploying.value = false
  }
}

async function downloadEdge(): Promise<void> {
  if (!model.value) return
  if (!edgeTopic.value.trim()) {
    notifications.error('Informe o tópico', 'O app edge precisa saber qual tópico escutar.')
    return
  }
  deploying.value = true
  try {
    await activate('edge')
    await downloadEdgePackage(model.value.id, edgeSystem.value)
    notifications.success(
      'Pacote baixado',
      'Descompacte e dê dois cliques no executável. O painel abre no navegador.',
    )
  } catch (error) {
    notifications.error('Falha ao gerar o pacote', apiErrorMessage(error))
  } finally {
    deploying.value = false
  }
}

function startStatusPolling(): void {
  stopStatusPolling()
  statusTimer = setInterval(() => {
    if (model.value && model.value.deployment !== 'none') void refreshStatus()
  }, 5000)
}

function stopStatusPolling(): void {
  if (statusTimer) clearInterval(statusTimer)
  statusTimer = undefined
}

watch(sourceId, async () => {
  dataset.value = null
  model.value = null
  scores.value = []
  events.value = []
  if (source.value) {
    modelName.value = `Detector ${source.value.asset_name}`
    edgeTopic.value = source.value.topic
  }
  await loadModels()
})

watch(origin, () => {
  dataset.value = null
  dataError.value = ''
  fileName.value = ''
})

const statusBadge = computed(() => {
  const status = model.value?.last_status
  if (status === 'anomalia') return { cls: 'overdue', text: 'ANOMALIA' }
  if (status === 'ok') return { cls: 'ontime', text: 'OK' }
  return { cls: 'neutral', text: 'sem leitura ainda' }
})

defineExpose({ toggleMark, marks, selectedVars, dataset })

onMounted(async () => {
  await loadSources()
  startStatusPolling()
})
onBeforeUnmount(stopStatusPolling)
</script>

<template>
  <div class="ml-page">
    <PageHeader
      title="Machine Learning · detector de anomalias"
      subtitle="Treine com o histórico do ativo ou com um JSON importado, marque falhas conhecidas e escolha onde o modelo roda."
    >
      <template #actions>
        <Button
          label="Dados de produção"
          icon="pi pi-arrow-left"
          outlined
          @click="router.push({ name: 'production' })"
        />
      </template>
    </PageHeader>

    <div v-if="sourcesLoaded && !sources.length" class="alert warning" data-test="no-sources">
      Nenhum ativo com conexão MQTT cadastrada. O modelo pertence a um ativo: cadastre um ativo
      e a conexão MQTT dele antes de treinar (o JSON importado é só o dado de treino).
    </div>

    <div v-if="!canManage" class="alert info">
      Seu perfil pode consultar os modelos, mas treinar e implantar exigem o perfil analista ou
      administrador.
    </div>

    <!-- 1. Dados -->
    <section class="card">
      <div class="card-title">
        <h3><span class="step">1</span> Dados de treino</h3>
        <span v-if="dataset" class="hint">
          {{ dataset.count }} leituras · {{ formatDateTime(readings[0]?.t) }} até
          {{ formatDateTime(readings[readings.length - 1]?.t) }}
        </span>
      </div>
      <div class="filters-grid ml-data-grid">
        <div class="field">
          <label for="ml-source">Ativo (fonte MQTT)</label>
          <Select
            id="ml-source"
            v-model="sourceId"
            :options="sources"
            option-label="asset_name"
            option-value="id"
            placeholder="Selecione o ativo"
            data-test="ml-source"
          />
          <small v-if="source" class="muted topic-hint">{{ source.topic }}</small>
        </div>
        <div class="field">
          <label>Origem dos dados</label>
          <div class="choice-row">
            <label class="choice" :class="{ active: origin === 'historico' }">
              <input v-model="origin" type="radio" value="historico" /> Histórico do CMMS
            </label>
            <label class="choice" :class="{ active: origin === 'importado' }">
              <input v-model="origin" type="radio" value="importado" data-test="origin-import" />
              Importar JSON
            </label>
          </div>
        </div>
        <template v-if="origin === 'historico'">
          <div class="field">
            <label for="ml-start">De</label>
            <input id="ml-start" v-model="start" type="date" class="p-inputtext" />
          </div>
          <div class="field">
            <label for="ml-end">Até</label>
            <input id="ml-end" v-model="end" type="date" class="p-inputtext" />
          </div>
        </template>
        <div v-else class="field" style="grid-column: span 2">
          <label for="ml-file">Arquivo JSON (exportado do MFM ou do CMMS)</label>
          <input
            id="ml-file"
            type="file"
            accept=".json,application/json"
            class="p-inputtext"
            data-test="ml-file"
            @change="onFile"
          />
          <small class="muted">
            {{ fileName ? `Arquivo: ${fileName}` : 'Os dados importados não são gravados na base.' }}
          </small>
        </div>
      </div>
      <div class="flex gap-2 mt-4 align-center">
        <Button
          v-if="origin === 'historico'"
          label="Carregar histórico"
          icon="pi pi-download"
          :loading="loadingData"
          :disabled="!sourceId"
          data-test="load-history"
          @click="loadHistory"
        />
        <span v-if="loadingData && origin === 'importado'" class="muted">
          <i class="pi pi-spin pi-spinner"></i> Lendo o arquivo…
        </span>
      </div>
      <div v-if="dataError" class="alert error mt-2">{{ dataError }}</div>
    </section>

    <!-- 2. Variáveis e falhas -->
    <section v-if="dataset" class="card">
      <div class="card-title">
        <h3><span class="step">2</span> Variáveis e falhas conhecidas</h3>
        <span class="hint">{{ marks.size }} leitura(s) marcada(s) como falha</span>
      </div>
      <div class="ml-vars-layout">
        <aside class="var-list">
          <div v-for="group in variableGroups" :key="group.group" class="var-group">
            <div class="var-group-title">{{ group.title }}</div>
            <label v-for="item in group.items" :key="item.name" class="var-item">
              <Checkbox v-model="selectedVars" :value="item.name" :input-id="item.name" />
              <span>{{ item.label }}</span>
              <small class="muted">{{ item.count }}</small>
            </label>
          </div>
        </aside>
        <div>
          <div class="flex flex-wrap gap-2 align-center chart-toolbar">
            <div class="choice-row">
              <label class="choice small" :class="{ active: markMode === 'ponto' }">
                <input v-model="markMode" type="radio" value="ponto" /> Marcar ponto
              </label>
              <label class="choice small" :class="{ active: markMode === 'intervalo' }">
                <input v-model="markMode" type="radio" value="intervalo" /> Marcar intervalo
              </label>
            </div>
            <label class="var-item" style="margin: 0">
              <Checkbox v-model="normalized" binary input-id="ml-normalized" />
              <span>Mesma escala (z)</span>
            </label>
            <Button
              label="Limpar marcações"
              icon="pi pi-eraser"
              text
              size="small"
              :disabled="!marks.size"
              @click="clearMarks"
            />
          </div>
          <p class="hint muted" style="margin: 6px 0 8px">
            Clique no gráfico para marcar falhas que já aconteceram.
            <template v-if="markMode === 'intervalo'">
              {{ rangeStart === null ? 'Clique no início do intervalo.' : 'Agora clique no fim do intervalo.' }}
            </template>
            As leituras marcadas ficam fora do "normal" e ajudam a escolher o limiar.
          </p>
          <div v-if="selectedVars.length" class="ml-chart" data-test="data-chart">
            <Chart type="line" :data="dataChart" :options="dataChartOptions" style="height: 100%" />
          </div>
          <EmptyState v-else message="Selecione ao menos uma variável." icon="pi pi-check-square" />
        </div>
      </div>
    </section>

    <!-- 3. Treino -->
    <section v-if="dataset" class="card">
      <div class="card-title">
        <h3><span class="step">3</span> Treinar o modelo</h3>
      </div>
      <div class="filters-grid" style="grid-template-columns: 2fr 1fr auto">
        <div class="field">
          <label for="ml-name">Nome do modelo</label>
          <input id="ml-name" v-model="modelName" class="p-inputtext" />
        </div>
        <div class="field">
          <label for="ml-persistence">Leituras anômalas seguidas para abrir a ordem</label>
          <InputNumber id="ml-persistence" v-model="persistence" :min="1" :max="20" show-buttons />
        </div>
        <Button
          label="Treinar modelo"
          icon="pi pi-sparkles"
          :loading="training"
          :disabled="!canManage || !selectedVars.length || !source"
          data-test="train"
          @click="train"
        />
      </div>
      <p class="hint muted" style="margin: 10px 0 0">
        Como funciona: cada variável é comparada com o comportamento normal (z = distância em
        desvios-padrão). O <strong>score</strong> resume as variáveis escolhidas; acima do limiar, a
        leitura é anômala.
      </p>
      <div v-if="trainError" class="alert error mt-2">{{ trainError }}</div>

      <template v-if="model && scores.length">
        <div class="stat-grid ml-stats mt-4" data-test="metrics">
          <div class="stat-card">
            <span class="stat-label">Limiar do score</span>
            <span class="stat-value">{{ model.metrics.threshold }}</span>
          </div>
          <div class="stat-card">
            <span class="stat-label">Falhas marcadas detectadas</span>
            <span class="stat-value">
              {{ model.metrics.marked_failures ? `${model.metrics.detected_failures}/${model.metrics.marked_failures}` : '—' }}
            </span>
          </div>
          <div class="stat-card">
            <span class="stat-label">Falsos alarmes no normal</span>
            <span class="stat-value">
              {{ model.metrics.false_alarms }}
              <small class="muted">({{ (model.metrics.false_alarm_rate * 100).toFixed(1) }}%)</small>
            </span>
          </div>
          <div class="stat-card">
            <span class="stat-label">Ordens que o histórico teria aberto</span>
            <span class="stat-value">{{ model.metrics.historical_orders }}</span>
          </div>
        </div>
        <div v-if="model.metrics.warning" class="alert warning mt-2">
          {{ model.metrics.warning }}
        </div>
        <p class="hint muted">
          Limiar {{ model.metrics.threshold_basis }}. {{ model.metrics.normal_readings }} leituras
          normais usadas.
          <template v-if="model.metrics.dropped_variables.length">
            Fora do modelo:
            {{ model.metrics.dropped_variables.map((d) => `${short(d.variable)} (${d.reason})`).join(', ') }}.
          </template>
        </p>
        <div class="ml-chart" style="height: 260px" data-test="score-chart">
          <Chart type="line" :data="scoreChart" :options="scoreChartOptions" style="height: 100%" />
        </div>
      </template>
    </section>

    <!-- 4. Implantação -->
    <section v-if="model" class="card">
      <div class="card-title">
        <h3><span class="step">4</span> Onde o modelo vai rodar</h3>
        <span class="badge" :class="model.deployment === 'none' ? 'neutral' : 'ontime'">
          {{ model.deployment_display }}
        </span>
      </div>
      <p class="muted" style="margin-top: 0">
        Modelo <strong>{{ model.name }}</strong> · {{ model.variables.length }} variável(is) ·
        limiar {{ model.params.threshold }} · ordem aberta após {{ model.persistence }} anômalas
        seguidas.
      </p>
      <div class="deploy-grid">
        <label class="deploy-option" :class="{ active: target === 'background' }">
          <input v-model="target" type="radio" value="background" />
          <div>
            <strong><i class="pi pi-server"></i> Background no CMMS</strong>
            <p>
              O CMMS avalia cada mensagem que chega do broker e abre a ordem de manutenção aqui
              mesmo. Nada para instalar.
            </p>
            <Button
              v-if="target === 'background'"
              :label="model.deployment === 'background' ? 'Ativo no CMMS' : 'Ativar no CMMS'"
              icon="pi pi-play"
              :disabled="!canManage || model.deployment === 'background'"
              :loading="deploying"
              data-test="deploy-background"
              @click.prevent="activate('background')"
            />
          </div>
        </label>
        <label class="deploy-option" :class="{ active: target === 'edge' }">
          <input v-model="target" type="radio" value="edge" data-test="target-edge" />
          <div>
            <strong><i class="pi pi-microchip"></i> Edge computing</strong>
            <p>
              Baixe um app que roda no computador da bancada, escuta o Mosquitto local e abre a
              ordem no CMMS sozinho.
            </p>
            <template v-if="target === 'edge'">
              <div class="field mt-2">
                <label for="edge-broker">Endereço do Mosquitto local</label>
                <input
                  id="edge-broker"
                  v-model="edgeBroker"
                  class="p-inputtext"
                  placeholder="mqtt://127.0.0.1:1883"
                />
              </div>
              <div class="field mt-2">
                <label for="edge-topic">Tópico</label>
                <input id="edge-topic" v-model="edgeTopic" class="p-inputtext" />
              </div>
              <div class="field mt-2">
                <label for="edge-system">Sistema do computador</label>
                <Select
                  id="edge-system"
                  v-model="edgeSystem"
                  :options="systemOptions"
                  option-label="label"
                  option-value="value"
                />
              </div>
              <Button
                class="mt-2"
                label="Baixar app edge"
                icon="pi pi-download"
                :disabled="!canManage"
                :loading="deploying"
                data-test="download-edge"
                @click.prevent="downloadEdge"
              />
              <small class="muted" style="display: block; margin-top: 6px">
                Descompacte e dê dois cliques no executável. Cada download gera uma chave nova e
                invalida a anterior.
              </small>
            </template>
          </div>
        </label>
      </div>

      <div v-if="model.deployment !== 'none'" class="status-panel mt-4" data-test="status-panel">
        <div class="card-title" style="margin-bottom: 8px">
          <h3 style="font-size: 0.95rem">Funcionamento agora</h3>
          <Button
            label="Desativar"
            icon="pi pi-stop"
            text
            size="small"
            severity="danger"
            :disabled="!canManage"
            @click="activate('none')"
          />
        </div>
        <div class="status-row">
          <div>
            <span class="stat-label">Situação</span>
            <span class="badge" :class="statusBadge.cls">{{ statusBadge.text }}</span>
          </div>
          <div>
            <span class="stat-label">Último score</span>
            <strong>{{ model.last_score ?? '—' }}</strong>
          </div>
          <div>
            <span class="stat-label">Sequência</span>
            <strong>{{ model.consecutive }}/{{ model.persistence }}</strong>
          </div>
          <div>
            <span class="stat-label">Leituras avaliadas</span>
            <strong>{{ model.readings_evaluated }}</strong>
          </div>
          <div>
            <span class="stat-label">Última leitura</span>
            <strong>{{ formatDateTime(model.last_reading_at) }}</strong>
          </div>
        </div>
        <div v-if="model.deployment === 'edge'" class="status-row mt-2">
          <div>
            <span class="stat-label">App edge</span>
            <span class="badge" :class="model.edge_online ? 'ontime' : 'soon'">
              {{ model.edge_online ? 'online' : 'aguardando o app' }}
            </span>
          </div>
          <div>
            <span class="stat-label">Mosquitto local</span>
            <span class="badge" :class="model.edge_status.broker_connected ? 'ontime' : 'overdue'">
              {{ model.edge_status.broker_connected ? 'conectado' : 'desconectado' }}
            </span>
          </div>
          <div>
            <span class="stat-label">Computador</span>
            <strong>{{ model.edge_status.host || '—' }}</strong>
          </div>
          <div>
            <span class="stat-label">Mensagens recebidas</span>
            <strong>{{ model.edge_status.messages_received ?? 0 }}</strong>
          </div>
          <div>
            <span class="stat-label">Último contato</span>
            <strong>{{ formatDateTime(model.edge_last_seen_at) }}</strong>
          </div>
        </div>

        <h4 class="mt-4" style="margin-bottom: 6px">Ordens abertas pelo detector</h4>
        <table class="ml-table">
          <thead>
            <tr><th>Leitura</th><th>Score</th><th>Origem</th><th>Ordem</th></tr>
          </thead>
          <tbody>
            <tr v-for="event in events" :key="event.id">
              <td>{{ formatDateTime(event.reading_at) }}</td>
              <td>{{ event.score.toFixed(2) }}</td>
              <td>{{ event.origin === 'edge' ? 'edge' : 'CMMS' }}</td>
              <td>
                <router-link
                  v-if="event.order_id"
                  :to="{ name: 'order-detail', params: { id: event.order_id } }"
                >
                  OM-{{ event.order_number }}
                </router-link>
                <span class="muted">
                  {{ event.order_created ? ' aberta' : ' (anotada na ordem já aberta)' }}
                </span>
              </td>
            </tr>
            <tr v-if="!events.length">
              <td colspan="4" class="muted">Nenhum episódio de anomalia até agora.</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- Modelos existentes -->
    <section v-if="models.length" class="card">
      <div class="card-title">
        <h3>Modelos deste ativo</h3>
        <span class="hint">{{ models.length }}</span>
      </div>
      <table class="ml-table">
        <thead>
          <tr><th>Nome</th><th>Criado em</th><th>Variáveis</th><th>Onde roda</th><th>Situação</th><th></th></tr>
        </thead>
        <tbody>
          <tr v-for="item in models" :key="item.id" :class="{ selected: model?.id === item.id }">
            <td>{{ item.name }}</td>
            <td>{{ formatDateTime(item.created_at) }}</td>
            <td>{{ item.variables.map(short).join(', ') }}</td>
            <td>{{ item.deployment_display }}</td>
            <td>{{ item.last_status || '—' }}</td>
            <td><Button label="Abrir" text size="small" @click="selectModel(item)" /></td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>

<style scoped>
.step {
  display: inline-grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--cmms-primary);
  color: #fff;
  font-size: 0.78rem;
  margin-right: 6px;
}
.ml-data-grid {
  grid-template-columns: 1.3fr 1.3fr 1fr 1fr;
}
.choice-row {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.choice {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  border: 1px solid var(--cmms-border);
  border-radius: 10px;
  cursor: pointer;
  font-size: 0.86rem;
  font-weight: 500;
  color: var(--cmms-ink);
}
.choice.small {
  padding: 5px 10px;
  font-size: 0.8rem;
}
.choice.active {
  border-color: var(--cmms-primary);
  background: var(--cmms-primary-soft);
}
.ml-vars-layout {
  display: grid;
  grid-template-columns: minmax(200px, 260px) 1fr;
  gap: 16px;
}
.topic-hint {
  word-break: break-all;
}
.var-list {
  align-self: start;
  border: 1px solid var(--cmms-border);
  border-radius: 10px;
  padding: 10px;
  max-height: 420px;
  overflow: auto;
}
.var-group + .var-group {
  margin-top: 10px;
}
.var-group-title {
  font-size: 0.72rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--cmms-muted);
  margin-bottom: 4px;
}
.var-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 3px 0;
  font-size: 0.86rem;
  cursor: pointer;
}
.var-item small {
  margin-left: auto;
}
.ml-chart {
  height: 340px;
  cursor: crosshair;
}
.ml-stats {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}
.deploy-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
}
.deploy-option {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  border: 1px solid var(--cmms-border);
  border-radius: 12px;
  padding: 14px;
  cursor: pointer;
}
.deploy-option.active {
  border-color: var(--cmms-primary);
  box-shadow: 0 0 0 3px var(--cmms-primary-soft);
}
.deploy-option p {
  margin: 4px 0 10px;
  color: var(--cmms-muted);
  font-size: 0.86rem;
}
.deploy-option input[type='radio'] {
  margin-top: 4px;
}
.status-panel {
  border-top: 1px solid var(--cmms-border);
  padding-top: 14px;
}
.status-row {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
}
.status-row > div {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.ml-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.86rem;
}
.ml-table th,
.ml-table td {
  text-align: left;
  padding: 7px 6px;
  border-bottom: 1px solid var(--cmms-border);
}
.ml-table th {
  color: var(--cmms-muted);
  font-weight: 600;
}
.ml-table tr.selected td {
  background: var(--cmms-primary-soft);
}
@media (max-width: 900px) {
  .ml-data-grid,
  .ml-vars-layout,
  .deploy-grid,
  .ml-stats,
  .status-row {
    grid-template-columns: 1fr;
  }
}
</style>
