<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import Button from 'primevue/button'
import MultiSelect from 'primevue/multiselect'
import Select from 'primevue/select'

import AssetMqttDialog from '@/components/AssetMqttDialog.vue'
import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import SignalChart from '@/components/SignalChart.vue'
import { apiErrorMessage } from '@/api/http'
import { getMqttStatus } from '@/api/integrations'
import {
  createTelemetrySource,
  fetchLatest,
  fetchSeries,
  fetchSourcesGrouped,
  fetchVariables,
  listSourcesForAsset,
  updateTelemetrySource,
} from '@/api/telemetry'
import type {
  MqttBrokerStatus,
  SeriesResponse,
  TelemetryGrouped,
  TelemetryMessage,
  TelemetrySource,
} from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { useNotificationsStore } from '@/stores/notifications'

const router = useRouter()
const auth = useAuthStore()
const notifications = useNotificationsStore()

const broker = ref<MqttBrokerStatus | null>(null)
const grouped = ref<TelemetryGrouped | null>(null)
const loading = ref(true)
const search = ref('')
const selected = ref<TelemetrySource | null>(null)

const latestPayload = ref<Record<string, unknown> | null>(null)
const latestMessages = ref<TelemetryMessage[]>([])
const lastReceivedAt = ref<string | null>(null)
const paused = ref(false)
const refreshing = ref(false)
const now = ref(Date.now())

const rangeMinutes = ref(360)
const variables = ref<Array<{ name: string; numeric: boolean; count: number }>>([])
const selectedVariables = ref<string[]>([])
const seriesData = ref<SeriesResponse[]>([])
const seriesLoading = ref(false)
const seriesError = ref('')
let lastSeriesAt = 0

const configureVisible = ref(false)
const configureSource = ref<TelemetrySource | null>(null)
const configureError = ref('')
const savingConfig = ref(false)

let pollTimer: ReturnType<typeof setInterval> | undefined
let brokerTimer: ReturnType<typeof setInterval> | undefined
let sourcesTimer: ReturnType<typeof setInterval> | undefined

const rangeOptions = [
  { label: 'Últimos 15 minutos', value: 15 },
  { label: 'Última hora', value: 60 },
  { label: 'Últimas 6 horas', value: 360 },
  { label: 'Últimas 24 horas', value: 1440 },
]

const sources = computed(() => [
  ...(grouped.value?.connected ?? []),
  ...(grouped.value?.disconnected ?? []),
])

const filteredSources = computed(() => {
  const term = search.value.trim().toLowerCase()
  if (!term) return sources.value
  return sources.value.filter((source) =>
    `${source.asset_name} ${source.asset_code} ${source.topic}`.toLowerCase().includes(term),
  )
})

const numericVariables = computed(() => variables.value.filter((item) => item.numeric))

const flatLatest = computed(() => {
  if (!latestPayload.value) return []
  return Object.entries(flatten(latestPayload.value)).slice(0, 12)
})

const stale = computed(() => {
  if (!lastReceivedAt.value || !selected.value) return !lastReceivedAt.value
  const age = (now.value - new Date(lastReceivedAt.value).getTime()) / 60000
  return age > selected.value.inactivity_limit_minutes
})

const gaps = computed(() => seriesData.value.reduce((total, item) => total + item.gaps, 0))

function flatten(value: unknown, prefix = ''): Record<string, unknown> {
  const result: Record<string, unknown> = {}
  if (value && typeof value === 'object' && !Array.isArray(value)) {
    for (const [key, item] of Object.entries(value as Record<string, unknown>)) {
      const path = prefix ? `${prefix}.${key}` : key
      if (item && typeof item === 'object' && !Array.isArray(item)) {
        Object.assign(result, flatten(item, path))
      } else {
        result[path] = item
      }
    }
  } else if (prefix) {
    result[prefix] = value
  }
  return result
}

function displayValue(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'number') {
    return Number.isInteger(value) ? String(value) : value.toFixed(2)
  }
  if (typeof value === 'boolean') return value ? 'Sim' : 'Não'
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

function formatDateTime(value: string | null): string {
  if (!value) return '—'
  return new Date(value).toLocaleString('pt-BR')
}

function rangeStart(): string {
  return new Date(Date.now() - rangeMinutes.value * 60000).toISOString()
}

async function refreshAll(): Promise<void> {
  await Promise.all([loadBroker(), loadSources()])
}

async function loadBroker(): Promise<void> {
  try {
    broker.value = await getMqttStatus()
  } catch {
    // O monitoramento continua funcional mesmo se o status falhar.
  }
}

async function loadSources(): Promise<void> {
  try {
    grouped.value = await fetchSourcesGrouped()
    if (!selected.value) {
      const first = grouped.value.connected[0] ?? grouped.value.disconnected[0]
      if (first) await selectSource(first)
    } else {
      const current = sources.value.find((item) => item.id === selected.value?.id)
      if (current) {
        selected.value = current
      } else {
        selected.value = null
        stopPolling()
        if (sources.value.length > 0) await selectSource(sources.value[0])
      }
    }
  } catch (error) {
    notifications.error('Falha ao carregar ativos MQTT', apiErrorMessage(error))
  } finally {
    loading.value = false
  }
}

async function selectSource(source: TelemetrySource): Promise<void> {
  selected.value = source
  latestPayload.value = null
  latestMessages.value = []
  lastReceivedAt.value = null
  seriesData.value = []
  variables.value = []
  selectedVariables.value = []
  seriesError.value = ''
  await Promise.all([loadLatest(true), loadVariables()])
  startPolling()
}

async function loadLatest(initial = false): Promise<void> {
  if (!selected.value) return
  refreshing.value = true
  try {
    const response = await fetchLatest(selected.value.id)
    if (initial) {
      latestMessages.value = response.messages
      latestPayload.value = response.latest_payload
    } else if (response.messages.length > 0) {
      latestMessages.value = [...response.messages, ...latestMessages.value].slice(0, 50)
      latestPayload.value = response.messages[0].payload
    }
    if (response.last_received_at) {
      lastReceivedAt.value = response.last_received_at
      if (selected.value) {
        selected.value = {
          ...selected.value,
          connected: response.connected,
          last_message_at: response.last_received_at,
        }
      }
    }
    now.value = Date.now()
  } catch (error) {
    notifications.error('Falha na atualização do ativo', apiErrorMessage(error))
  } finally {
    refreshing.value = false
  }
}

async function loadVariables(): Promise<void> {
  if (!selected.value) return
  try {
    const response = await fetchVariables(selected.value.id, { start: rangeStart() })
    variables.value = response.variables
    const available = new Set(
      response.variables.filter((item) => item.numeric).map((item) => item.name),
    )
    selectedVariables.value = selectedVariables.value.filter((name) => available.has(name))
    if (selectedVariables.value.length === 0 && numericVariables.value.length > 0) {
      const preferred = (selected.value?.expected_variables ?? []).find((name) =>
        available.has(name),
      )
      selectedVariables.value = [preferred ?? numericVariables.value[0].name]
    }
    await loadSeries()
  } catch (error) {
    notifications.error('Falha ao carregar variáveis', apiErrorMessage(error))
  }
}

async function loadSeries(): Promise<void> {
  if (!selected.value || selectedVariables.value.length === 0) {
    seriesData.value = []
    return
  }
  seriesLoading.value = true
  seriesError.value = ''
  try {
    const responses = await Promise.all(
      selectedVariables.value.map((variable) =>
        fetchSeries(selected.value!.id, variable, { start: rangeStart() }),
      ),
    )
    const numeric = responses.filter((item) => item.numeric)
    seriesData.value = numeric
    if (numeric.length === 0) {
      seriesError.value =
        responses[0]?.message || 'As variáveis selecionadas não possuem dados numéricos.'
    }
    lastSeriesAt = Date.now()
  } catch (error) {
    seriesError.value = apiErrorMessage(error)
    seriesData.value = []
  } finally {
    seriesLoading.value = false
  }
}

function onVariablesChange(event: { value?: string[] }): void {
  const value = event.value ?? []
  if (value.length > 4) {
    notifications.warning('Limite de sinais', 'Selecione no máximo quatro variáveis por vez.')
    selectedVariables.value = value.slice(0, 4)
  }
  void loadSeries()
}

async function onRangeChange(): Promise<void> {
  await loadVariables()
}

function togglePause(): void {
  paused.value = !paused.value
  if (!paused.value) {
    void loadLatest()
    void loadSeries()
  }
}

function startPolling(): void {
  stopPolling()
  pollTimer = setInterval(() => {
    now.value = Date.now()
    if (paused.value) return
    void loadLatest()
    if (Date.now() - lastSeriesAt > 15000) void loadSeries()
  }, 5000)
}

function stopPolling(): void {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = undefined
  }
}

async function openConfigure(): Promise<void> {
  if (!selected.value) return
  configureError.value = ''
  configureSource.value = null
  try {
    const sourcesForAsset = await listSourcesForAsset(selected.value.asset)
    configureSource.value = sourcesForAsset[0] ?? null
  } catch (error) {
    configureError.value = apiErrorMessage(error)
  }
  configureVisible.value = true
}

async function saveMqtt(payload: {
  topic: string
  expected_variables: string[]
  inactivity_limit_minutes: number
  description: string
  is_active: boolean
}): Promise<void> {
  if (!selected.value) return
  if (!payload.topic) {
    configureError.value = 'Informe o tópico MQTT.'
    return
  }
  savingConfig.value = true
  configureError.value = ''
  try {
    const body = {
      ...payload,
      asset: selected.value.asset,
    }
    const saved = configureSource.value
      ? await updateTelemetrySource(configureSource.value.id, body)
      : await createTelemetrySource(body)
    configureVisible.value = false
    notifications.success('Configuração MQTT salva', 'O backend vai assinar o tópico.')
    await loadSources()
    const updated = sources.value.find((item) => item.id === saved.id)
    if (updated) await selectSource(updated)
  } catch (error) {
    configureError.value = apiErrorMessage(error)
  } finally {
    savingConfig.value = false
  }
}

onMounted(async () => {
  await refreshAll()
  brokerTimer = setInterval(loadBroker, 10000)
  sourcesTimer = setInterval(loadSources, 20000)
})

onBeforeUnmount(() => {
  stopPolling()
  if (brokerTimer) clearInterval(brokerTimer)
  if (sourcesTimer) clearInterval(sourcesTimer)
})
</script>

<template>
  <div>
    <PageHeader
      title="Monitoramento MQTT"
      subtitle="Ativos conectados, sinais em tempo real e dados persistidos pelo backend."
    >
      <template #actions>
        <Button
          v-if="auth.can('admin.integrations')"
          label="Configurar broker"
          icon="pi pi-cog"
          outlined
          @click="router.push({ name: 'admin-mqtt' })"
        />
        <Button label="Atualizar" icon="pi pi-refresh" @click="refreshAll" />
      </template>
    </PageHeader>

    <section class="card" data-test="broker-card">
      <div class="card-title">
        <h3>
          <span class="dot" :class="{ off: !broker?.is_connected }"></span>
          Broker MQTT
        </h3>
        <span class="badge" :class="broker?.is_connected ? 'ontime' : 'soon'">
          {{ broker?.is_connected ? 'Conectado' : broker?.enabled ? 'Desconectado' : 'Desabilitado' }}
        </span>
      </div>
      <div v-if="broker" class="filters-grid grid-broker">
        <div class="field">
          <label>Endpoint</label>
          <span><code>{{ broker.url || 'não configurado' }}</code></span>
        </div>
        <div class="field">
          <label>Último dado</label>
          <span>{{ formatDateTime(broker.last_message_at) }}</span>
        </div>
        <div class="field">
          <label>Ativos assinados</label>
          <span>{{ broker.active_sources }}</span>
        </div>
        <div class="field">
          <label>Tópicos</label>
          <span>{{ broker.subscribed_topics.length }}</span>
        </div>
      </div>
      <div v-if="broker && !broker.enabled" class="alert warning mt-2">
        O broker está desabilitado. Um administrador pode configurá-lo em
        <strong>Administração &gt; Broker MQTT</strong>.
      </div>
      <div v-else-if="broker?.last_error" class="alert error mt-2">
        {{ broker.last_error }}
      </div>
      <div v-else-if="broker" class="hint muted mt-2">
        Conectado em {{ formatDateTime(broker.last_connected_at) }} · worker
        {{ broker.worker_running ? 'ativo' : 'inativo' }} · credenciais protegidas no backend.
      </div>
    </section>

    <div class="tree-panel mt-4">
      <section class="card">
        <div class="card-title">
          <h3>Ativos com MQTT</h3>
          <span class="badge neutral">{{ filteredSources.length }}</span>
        </div>
        <div class="field">
          <input v-model="search" class="p-inputtext" placeholder="Buscar ativo ou tópico" />
        </div>
        <div v-if="loading" class="mt-4 muted">
          <i class="pi pi-spin pi-spinner"></i> Carregando ativos…
        </div>
        <div v-else-if="filteredSources.length === 0" class="mt-4">
          <EmptyState
            message="Nenhum ativo com tópico MQTT."
            hint="Abra o inventário, selecione um ativo e clique no ícone de Wi-Fi."
            icon="pi pi-wifi"
          />
        </div>
        <div v-else class="flex mt-4" style="flex-direction: column; gap: 8px">
          <button
            v-for="source in filteredSources"
            :key="source.id"
            type="button"
            class="source-card"
            :class="{ selected: selected?.id === source.id, disconnected: !source.connected }"
            data-test="monitoring-source"
            @click="selectSource(source)"
          >
            <span class="dot" :class="{ off: !source.connected }"></span>
            <span style="text-align: left; min-width: 0">
              <strong style="font-size: 0.88rem">{{ source.asset_name }}</strong>
              <small class="muted" style="display: block">{{ source.topic }}</small>
              <small class="muted" style="display: block">
                {{ source.connected ? 'Recebendo dados' : 'Sem comunicação recente' }} ·
                {{ formatDateTime(source.last_message_at) }}
              </small>
            </span>
          </button>
        </div>
      </section>

      <section class="card">
        <div v-if="!selected">
          <EmptyState
            message="Selecione um ativo para monitorar os sinais."
            icon="pi pi-chart-line"
          />
        </div>
        <template v-else>
          <div class="card-title">
            <div>
              <h3 style="margin-bottom: 2px">{{ selected.asset_name }}</h3>
              <span class="hint">{{ selected.topic }} · {{ selected.plant_unit_name }} / {{ selected.line_name }}</span>
            </div>
            <div class="flex gap-2 align-center flex-wrap">
              <span class="badge" :class="selected.connected ? 'ontime' : 'soon'">
                {{ selected.connected ? 'Em comunicação' : 'Sem comunicação' }}
              </span>
              <Button
                :label="paused ? 'Retomar' : 'Pausar'"
                :icon="paused ? 'pi pi-play' : 'pi pi-pause'"
                size="small"
                outlined
                data-test="monitoring-pause"
                @click="togglePause"
              />
              <Button
                v-if="auth.can('telemetry.manage')"
                label="Tópico"
                icon="pi pi-pencil"
                size="small"
                text
                @click="openConfigure"
              />
            </div>
          </div>

          <div v-if="stale" class="alert warning">
            Sem dados recentes. Último valor conhecido de {{ formatDateTime(lastReceivedAt) }}.
          </div>
          <div v-else-if="paused" class="alert info">
            Atualização pausada. Último dado em {{ formatDateTime(lastReceivedAt) }}.
          </div>
          <div v-else class="alert info">
            Atualização automática a cada 5 s
            <i v-if="refreshing" class="pi pi-spin pi-spinner" style="margin-left: 6px"></i>
          </div>

          <div class="card-title mt-4">
            <h3>Últimos sinais</h3>
            <span class="hint">{{ formatDateTime(lastReceivedAt) }}</span>
          </div>
          <div v-if="flatLatest.length" class="filters-grid grid-3">
            <div v-for="[name, value] in flatLatest" :key="name" class="mini-order" style="cursor: default">
              <span>
                <small class="muted">{{ name }}</small>
                <strong style="display: block">{{ displayValue(value) }}</strong>
              </span>
            </div>
          </div>
          <EmptyState v-else message="Nenhum sinal recebido deste ativo." icon="pi pi-inbox" />

          <div class="card-title mt-4">
            <h3>Gráfico dos sinais</h3>
            <div class="flex gap-2 align-center flex-wrap">
              <Select
                v-model="rangeMinutes"
                :options="rangeOptions"
                option-label="label"
                option-value="value"
                size="small"
                aria-label="Período"
                data-test="monitoring-range"
                @change="onRangeChange"
              />
              <MultiSelect
                v-model="selectedVariables"
                :options="numericVariables"
                option-label="name"
                option-value="name"
                placeholder="Variáveis"
                display="chip"
                :max-selected-labels="4"
                size="small"
                data-test="monitoring-variables"
                @change="onVariablesChange"
              />
            </div>
          </div>
          <div v-if="seriesError" class="alert warning">{{ seriesError }}</div>
          <div v-else-if="seriesLoading && seriesData.length === 0" class="muted mt-2">
            <i class="pi pi-spin pi-spinner"></i> Carregando séries…
          </div>
          <SignalChart v-else-if="seriesData.length" :series="seriesData" :height="340" />
          <EmptyState
            v-else
            message="Selecione uma variável numérica para ver o gráfico."
            hint="Os dados são gravados no banco e atualizados automaticamente."
          />
          <p v-if="seriesData.length" class="hint muted" style="margin: 6px 0 0">
            {{ gaps }} lacuna(s) preservadas — sem interpolação de valores ausentes.
          </p>

          <details class="mt-4">
            <summary class="muted" style="cursor: pointer">Ver JSON original recebido</summary>
            <pre v-if="latestPayload" class="json-block mt-2">{{ JSON.stringify(latestPayload, null, 2) }}</pre>
            <EmptyState v-else message="Nenhum payload recebido." />
          </details>
        </template>
      </section>
    </div>

    <AssetMqttDialog
      v-model:visible="configureVisible"
      :asset="selected ? { id: selected.asset, name: selected.asset_name, code: selected.asset_code } : null"
      :source="configureSource"
      :saving="savingConfig"
      :error="configureError"
      @save="saveMqtt"
    />
  </div>
</template>
