<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import Button from 'primevue/button'
import Chart from 'primevue/chart'
import {
  CategoryScale,
  Chart as ChartJS,
  Filler,
  Legend,
  LineElement,
  LinearScale,
  PointElement,
  Tooltip,
} from 'chart.js'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import Dialog from 'primevue/dialog'
import Select from 'primevue/select'

import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import StatusTag from '@/components/StatusTag.vue'
import {
  fetchHistory,
  fetchLatest,
  fetchSeries,
  fetchSourcesGrouped,
  fetchVariables,
} from '@/api/telemetry'
import { apiErrorMessage } from '@/api/http'
import type {
  SeriesResponse,
  TelemetryGrouped,
  TelemetryMessage,
  TelemetrySource,
  VariableInfo,
} from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { useNotificationsStore } from '@/stores/notifications'

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Filler,
  Tooltip,
  Legend,
)

const notifications = useNotificationsStore()
const auth = useAuthStore()
const router = useRouter()

const grouped = ref<TelemetryGrouped | null>(null)
const loading = ref(true)
const search = ref('')
const selected = ref<TelemetrySource | null>(null)
const latestMessages = ref<TelemetryMessage[]>([])
const latestPayload = ref<Record<string, unknown> | null>(null)
const lastReceivedAt = ref<string | null>(null)
const hasRecentData = ref(false)
const paused = ref(false)
const now = ref(Date.now())
const refreshing = ref(false)

const history = ref<Awaited<ReturnType<typeof fetchHistory>> | null>(null)
const historyLoading = ref(false)
const historyStart = ref('')
const historyEnd = ref('')
const historyPage = ref(1)
const historyError = ref('')

const variables = ref<VariableInfo[]>([])
const selectedVariable = ref('')
const series = ref<SeriesResponse | null>(null)
const seriesLoading = ref(false)
const seriesError = ref('')

const jsonVisible = ref(false)
const inspectedMessage = ref<TelemetryMessage | null>(null)

let pollTimer: ReturnType<typeof setInterval> | undefined

const connectedSources = computed(() => {
  const items = grouped.value?.connected ?? []
  return filterSources(items)
})
const disconnectedSources = computed(() => filterSources(grouped.value?.disconnected ?? []))

const stale = computed(() => {
  if (!lastReceivedAt.value || !selected.value) return !lastReceivedAt.value
  const ageMinutes = (now.value - new Date(lastReceivedAt.value).getTime()) / 60000
  return ageMinutes > selected.value.inactivity_limit_minutes
})

const chartData = computed(() => {
  const points = series.value?.points ?? []
  return {
    labels: points.map((point) =>
      new Date(point.timestamp).toLocaleTimeString('pt-BR', { hour12: false }),
    ),
    datasets: [
      {
        label: series.value?.variable ?? 'Variável',
        data: points.map((point) => point.value),
        borderColor: '#0f766e',
        backgroundColor: 'rgba(15, 118, 110, 0.12)',
        fill: true,
        tension: 0.25,
        spanGaps: false,
        pointRadius: 2,
      },
    ],
  }
})

function groupTitle(group: string): string {
  if (!group) return 'Raiz da mensagem'
  return group.split('.').join(' › ').replace(/\[\]/g, '[ ]')
}

// Variáveis organizadas por nível do JSON: as de dentro de "data[] › data" ficam juntas.
const variableGroups = computed(() => {
  const groups = new Map<string, Array<{ name: string; label: string }>>()
  const ordered = [...variables.value].sort((a, b) => Number(b.numeric) - Number(a.numeric))
  for (const item of ordered) {
    const group = item.group ?? (item.name.includes('.') ? item.name.slice(0, item.name.lastIndexOf('.')) : '')
    const label = item.label ?? item.name.slice(item.name.lastIndexOf('.') + 1)
    const list = groups.get(group) ?? []
    list.push({ name: item.name, label: item.numeric ? label : `${label} (texto)` })
    groups.set(group, list)
  }
  return [...groups.entries()]
    .sort(([a], [b]) => b.length - a.length)
    .map(([group, items]) => ({ label: groupTitle(group), items }))
})

function openMachineLearning(): void {
  void router.push({ name: 'ml', query: selected.value ? { source: selected.value.id } : {} })
}

const chartOptions = {
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  plugins: { legend: { display: true } },
  scales: { x: { ticks: { maxTicksLimit: 8 } }, y: { beginAtZero: false } },
}

function filterSources(items: TelemetrySource[]): TelemetrySource[] {
  const term = search.value.trim().toLowerCase()
  if (!term) return items
  return items.filter((source) =>
    `${source.asset_name} ${source.asset_code} ${source.topic}`.toLowerCase().includes(term),
  )
}

function formatDateTime(value: string | null): string {
  if (!value) return '—'
  return new Date(value).toLocaleString('pt-BR')
}

function pretty(value: unknown): string {
  return JSON.stringify(value, null, 2)
}

async function loadSources(): Promise<void> {
  loading.value = true
  try {
    grouped.value = await fetchSourcesGrouped()
    if (!selected.value) {
      const first = grouped.value.connected[0] ?? grouped.value.disconnected[0]
      if (first) await selectSource(first)
    }
  } catch (error) {
    notifications.error('Falha ao carregar dados de produção', apiErrorMessage(error))
  } finally {
    loading.value = false
  }
}

async function selectSource(source: TelemetrySource): Promise<void> {
  stopPolling()
  selected.value = source
  latestMessages.value = []
  latestPayload.value = null
  lastReceivedAt.value = null
  hasRecentData.value = false
  paused.value = false
  history.value = null
  historyPage.value = 1
  historyError.value = ''
  variables.value = []
  selectedVariable.value = ''
  series.value = null
  seriesError.value = ''
  await Promise.all([loadLatest(true), loadHistory(), loadVariables()])
  startPolling()
}

async function loadLatest(initial = false): Promise<void> {
  if (!selected.value) return
  refreshing.value = true
  try {
    const since = !initial && lastReceivedAt.value ? lastReceivedAt.value : undefined
    const response = await fetchLatest(selected.value.id, since)
    if (initial) {
      latestMessages.value = response.messages
      latestPayload.value = response.latest_payload
    } else if (response.messages.length > 0) {
      latestMessages.value = [...response.messages, ...latestMessages.value].slice(0, 50)
      latestPayload.value = response.messages[0].payload
    }
    if (response.last_received_at) lastReceivedAt.value = response.last_received_at
    hasRecentData.value = Boolean(lastReceivedAt.value)
    now.value = Date.now()
  } catch (error) {
    notifications.error('Falha na atualização em tempo real', apiErrorMessage(error))
  } finally {
    refreshing.value = false
  }
}

async function loadHistory(): Promise<void> {
  if (!selected.value) return
  historyLoading.value = true
  historyError.value = ''
  try {
    history.value = await fetchHistory(selected.value.id, {
      start: historyStart.value || undefined,
      end: historyEnd.value || undefined,
      page: historyPage.value,
      page_size: 10,
    })
  } catch (error) {
    historyError.value = apiErrorMessage(error)
    history.value = null
  } finally {
    historyLoading.value = false
  }
}

async function loadVariables(): Promise<void> {
  if (!selected.value) return
  try {
    const response = await fetchVariables(selected.value.id, {
      start: historyStart.value || undefined,
      end: historyEnd.value || undefined,
    })
    variables.value = response.variables
    const firstNumeric = response.variables.find((item) => item.numeric)
    if (firstNumeric && !selectedVariable.value) {
      selectedVariable.value = firstNumeric.name
      await loadSeries()
    }
  } catch (error) {
    notifications.error('Falha ao carregar variáveis', apiErrorMessage(error))
  }
}

async function loadSeries(): Promise<void> {
  if (!selected.value || !selectedVariable.value) return
  seriesLoading.value = true
  seriesError.value = ''
  try {
    series.value = await fetchSeries(selected.value.id, selectedVariable.value, {
      start: historyStart.value || undefined,
      end: historyEnd.value || undefined,
    })
  } catch (error) {
    series.value = null
    seriesError.value = apiErrorMessage(error)
  } finally {
    seriesLoading.value = false
  }
}

function applyHistory(): void {
  historyPage.value = 1
  void Promise.all([loadHistory(), loadVariables()])
}

function goHistoryPage(page: number): void {
  const total = history.value?.count ?? 0
  const pages = Math.max(1, Math.ceil(total / (history.value?.page_size ?? 10)))
  if (page < 1 || page > pages) return
  historyPage.value = page
  void loadHistory()
}

function inspect(message: TelemetryMessage): void {
  inspectedMessage.value = message
  jsonVisible.value = true
}

function togglePause(): void {
  paused.value = !paused.value
  if (!paused.value) void loadLatest()
}

function startPolling(): void {
  stopPolling()
  pollTimer = setInterval(() => {
    if (!paused.value) {
      now.value = Date.now()
      void loadLatest()
    }
  }, 5000)
}

function stopPolling(): void {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = undefined
  }
}

function onVariableChange(): void {
  series.value = null
  void loadSeries()
}

onMounted(loadSources)
onBeforeUnmount(stopPolling)
</script>

<template>
  <div>
    <PageHeader
      title="Dados de produção"
      subtitle="Ativos conectados via IIoT, leitura em tempo real e histórico bruto em JSON."
    >
      <template #actions>
        <Button
          v-if="auth.can('telemetry.view')"
          label="Machine Learning"
          icon="pi pi-sparkles"
          data-test="open-ml"
          @click="openMachineLearning"
        />
        <Button label="Atualizar fontes" icon="pi pi-refresh" outlined @click="loadSources" />
      </template>
    </PageHeader>

    <div class="tree-panel">
      <section class="card">
        <div class="card-title">
          <h3>Ativos conectados</h3>
          <span class="badge ontime">
            {{ grouped?.counts.connected ?? 0 }} conectado(s)
          </span>
        </div>
        <div class="field">
          <input v-model="search" class="p-inputtext" placeholder="Buscar ativo ou tópico" />
        </div>
        <div v-if="loading" class="mt-4 muted">
          <i class="pi pi-spin pi-spinner"></i> Carregando fontes…
        </div>
        <template v-else>
          <div class="card-title mt-4">
            <h3 style="font-size: 0.9rem">Com comunicação</h3>
            <span class="hint">{{ connectedSources.length }}</span>
          </div>
          <div class="flex" style="flex-direction: column; gap: 8px">
            <button
              v-for="source in connectedSources"
              :key="source.id"
              type="button"
              class="source-card"
              :class="{ selected: selected?.id === source.id }"
              data-test="source-connected"
              @click="selectSource(source)"
            >
              <span class="dot"></span>
              <span style="text-align: left">
                <strong style="font-size: 0.86rem">{{ source.asset_name }}</strong>
                <small class="muted" style="display: block">{{ source.topic }}</small>
              </span>
            </button>
            <EmptyState
              v-if="connectedSources.length === 0"
              message="Nenhum ativo com comunicação recente."
              icon="pi pi-wifi"
            />
          </div>

          <div class="card-title mt-4">
            <h3 style="font-size: 0.9rem">Sem comunicação recente</h3>
            <span class="hint">{{ disconnectedSources.length }}</span>
          </div>
          <div class="flex" style="flex-direction: column; gap: 8px">
            <button
              v-for="source in disconnectedSources"
              :key="source.id"
              type="button"
              class="source-card disconnected"
              :class="{ selected: selected?.id === source.id }"
              data-test="source-disconnected"
              @click="selectSource(source)"
            >
              <span class="dot off"></span>
              <span style="text-align: left">
                <strong style="font-size: 0.86rem">{{ source.asset_name }}</strong>
                <small class="muted" style="display: block">
                  {{ source.last_message_at ? `Último dado ${formatDateTime(source.last_message_at)}` : 'Nunca recebeu dados' }}
                </small>
              </span>
            </button>
            <EmptyState
              v-if="disconnectedSources.length === 0"
              message="Todos os ativos cadastrados estão comunicando."
              icon="pi pi-check-circle"
            />
          </div>

          <div v-if="grouped?.assets_without_source.length" class="alert info mt-4">
            <strong>{{ grouped.counts.without_source }}</strong> ativo(s) sem integração IIoT
            cadastrada. Configure a fonte para acompanhá-los.
          </div>
        </template>
      </section>

      <section class="card">
        <div v-if="!selected">
          <EmptyState
            message="Selecione um ativo conectado."
            hint="Os dados em tempo real e o histórico aparecem aqui."
            icon="pi pi-wave-pulse"
          />
        </div>
        <template v-else>
          <div class="card-title">
            <div>
              <h3 style="margin-bottom: 2px">{{ selected.asset_name }}</h3>
              <span class="hint">{{ selected.topic }} · {{ selected.plant_unit_name }} / {{ selected.line_name }}</span>
            </div>
            <div class="flex gap-2 align-center">
              <span class="badge" :class="selected.connected ? 'ontime' : 'soon'">
                {{ selected.connected ? 'Conectado' : 'Sem conexão recente' }}
              </span>
              <Button
                :label="paused ? 'Retomar' : 'Pausar'"
                :icon="paused ? 'pi pi-play' : 'pi pi-pause'"
                size="small"
                outlined
                data-test="pause"
                @click="togglePause"
              />
            </div>
          </div>

          <div v-if="stale" class="alert warning">
            <i class="pi pi-exclamation-triangle"></i>
            Sem dados recentes. Exibindo o último valor conhecido
            <template v-if="lastReceivedAt"> de {{ formatDateTime(lastReceivedAt) }}</template>.
          </div>
          <div v-else-if="paused" class="alert info">
            Atualização automática pausada. Último dado em {{ formatDateTime(lastReceivedAt) }}.
          </div>
          <div v-else class="alert info">
            Atualização automática a cada 5 s · último dado em
            {{ formatDateTime(lastReceivedAt) }}
            <i v-if="refreshing" class="pi pi-spin pi-spinner" style="margin-left: 6px"></i>
          </div>

          <div class="detail-grid mt-4">
            <div>
              <div class="card-title"><h3>Últimos valores</h3></div>
              <pre v-if="latestPayload" class="json-block" data-test="latest-json">{{ pretty(latestPayload) }}</pre>
              <EmptyState v-else message="Nenhum dado recebido para este ativo." icon="pi pi-inbox" />

              <div class="card-title mt-4">
                <h3>Histórico</h3>
                <span class="hint">{{ history?.count ?? 0 }} registro(s)</span>
              </div>
              <div class="filters-grid" style="grid-template-columns: 1fr 1fr auto; align-items: end">
                <div class="field">
                  <label for="history-start">De</label>
                  <input id="history-start" v-model="historyStart" type="date" class="p-inputtext" />
                </div>
                <div class="field">
                  <label for="history-end">Até</label>
                  <input id="history-end" v-model="historyEnd" type="date" class="p-inputtext" />
                </div>
                <Button label="Consultar" icon="pi pi-search" @click="applyHistory" />
              </div>
              <div v-if="historyError" class="alert error mt-2">{{ historyError }}</div>
              <div class="table-wrap mt-2">
                <DataTable
                  :value="history?.results ?? []"
                  :loading="historyLoading"
                  data-key="id"
                  size="small"
                  responsive-layout="scroll"
                >
                  <Column header="Recebido em" style="width: 180px">
                    <template #body="{ data: row }">{{ formatDateTime(row.received_at) }}</template>
                  </Column>
                  <Column header="Situação" style="width: 110px">
                    <template #body="{ data: row }">
                      <span class="badge" :class="row.status === 'accepted' ? 'ontime' : 'overdue'">
                        {{ row.status_display }}
                      </span>
                    </template>
                  </Column>
                  <Column header="Payload">
                    <template #body="{ data: row }">
                      <code style="font-size: 0.72rem">{{ pretty(row.payload) }}</code>
                    </template>
                  </Column>
                  <Column header="" style="width: 80px">
                    <template #body="{ data: row }">
                      <Button icon="pi pi-code" text size="small" aria-label="Ver JSON" @click="inspect(row)" />
                    </template>
                  </Column>
                  <template #empty>
                    <EmptyState
                      message="Não há dados no período informado."
                      hint="Mantenha os filtros preenchidos e ajuste o intervalo."
                    />
                  </template>
                </DataTable>
              </div>
              <div class="pagination-bar">
                <span class="muted">Página {{ history?.page ?? 1 }}</span>
                <div class="flex gap-2">
                  <Button icon="pi pi-angle-left" text :disabled="(history?.page ?? 1) <= 1" @click="goHistoryPage((history?.page ?? 1) - 1)" />
                  <Button
                    icon="pi pi-angle-right"
                    text
                    :disabled="(history?.page ?? 1) * (history?.page_size ?? 10) >= (history?.count ?? 0)"
                    @click="goHistoryPage((history?.page ?? 1) + 1)"
                  />
                </div>
              </div>
            </div>

            <aside>
              <div class="card-title"><h3>Gráfico de variáveis</h3></div>
              <div class="field">
                <label for="variable">Variável</label>
                <Select
                  id="variable"
                  v-model="selectedVariable"
                  :options="variableGroups"
                  option-group-label="label"
                  option-group-children="items"
                  option-label="label"
                  option-value="name"
                  placeholder="Selecione"
                  filter
                  filter-placeholder="Buscar variável"
                  data-test="variable-select"
                  @change="onVariableChange"
                />
                <small v-if="selectedVariable" class="hint muted">{{ selectedVariable }}</small>
              </div>
              <div v-if="variables.length === 0" class="mt-4">
                <EmptyState message="Nenhuma variável identificada no período." />
              </div>
              <div v-if="seriesError" class="alert error mt-2">{{ seriesError }}</div>
              <div v-if="seriesLoading" class="mt-4 muted">
                <i class="pi pi-spin pi-spinner"></i> Carregando série…
              </div>
              <div v-else-if="series && !series.numeric" class="alert warning mt-2" data-test="non-numeric">
                {{ series.message || 'A variável selecionada não é numérica.' }}
              </div>
              <div v-else-if="series && series.points.length" style="height: 320px" class="mt-2">
                <Chart type="line" :data="chartData" :options="chartOptions" style="height: 100%" />
                <p class="hint muted" style="margin: 6px 0 0">
                  {{ series.gaps }} ponto(s) sem leitura (lacunas preservadas, sem interpolação).
                </p>
              </div>
              <div v-else-if="series" class="mt-2">
                <EmptyState message="Sem pontos para a variável no período." />
              </div>
            </aside>
          </div>
        </template>
      </section>
    </div>

    <Dialog v-model:visible="jsonVisible" header="JSON original" modal :style="{ width: '680px' }">
      <p v-if="inspectedMessage" class="muted" style="margin-top: 0">
        {{ inspectedMessage.topic }} · {{ formatDateTime(inspectedMessage.received_at) }} ·
        <StatusTag :status="inspectedMessage.status === 'accepted' ? 'encerrada' : 'cancelada'" />
      </p>
      <pre class="json-block" data-test="message-json">{{ pretty(inspectedMessage?.payload) }}</pre>
      <p v-if="inspectedMessage?.raw_payload" class="muted" style="font-size: 0.75rem">
        Payload bruto preservado ({{ inspectedMessage.raw_payload.length }} caracteres).
      </p>
    </Dialog>
  </div>
</template>
