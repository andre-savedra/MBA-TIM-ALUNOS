<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import Button from 'primevue/button'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Select from 'primevue/select'
import { useToast } from 'primevue/usetoast'
import {
  CategoryScale,
  Chart as ChartJS,
  Legend,
  LineElement,
  LinearScale,
  PointElement,
  Tooltip,
} from 'chart.js'
import { Line } from 'vue-chartjs'

import { errorMessage } from '@/api/client'
import { searchAssets } from '@/api/inventory'
import { createSource, latest, listSources, messages, series } from '@/api/telemetry'
import AutocompleteField, { type AutocompleteOption } from '@/components/AutocompleteField.vue'
import { useAuthStore } from '@/stores/auth'
import type { TelemetryMessage, TelemetrySeries, TelemetrySource } from '@/types/models'

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Tooltip, Legend)

const auth = useAuthStore()
const toast = useToast()

const sources = ref<TelemetrySource[]>([])
const selected = ref<TelemetrySource | null>(null)
const loadingSources = ref(false)
const search = ref('')
const communication = ref<'' | 'online' | 'offline'>('')

const latestData = ref<unknown>(null)
const latestMessages = ref<TelemetryMessage[]>([])
const lastUpdate = ref<string | null>(null)
const paused = ref(false)
const pollError = ref('')

const numericVariables = ref<string[]>([])
const selectedVariable = ref<string>('')
const chartSeries = ref<TelemetrySeries | null>(null)
const chartLoading = ref(false)
const chartError = ref('')

const historyStart = ref('')
const historyEnd = ref('')
const historyRows = ref<TelemetryMessage[]>([])
const historyCount = ref(0)
const historyPage = ref(1)
const historyLoading = ref(false)
const historyError = ref('')
const selectedMessage = ref<TelemetryMessage | null>(null)

const showCreate = ref(false)
const formError = ref('')
const saving = ref(false)
const form = reactive({
  asset: null as string | null,
  topic: '',
  variables: '',
  offlineAfter: '300',
})

const canManage = computed(() => auth.can('telemetry.manage'))

const chartData = computed(() => {
  const points = chartSeries.value?.points ?? []
  return {
    labels: points.map((point) => new Date(point.timestamp).toLocaleTimeString('pt-BR')),
    datasets: [
      {
        label: chartSeries.value?.variable ?? 'Variável',
        data: points.map((point) => point.value),
        borderColor: '#2563eb',
        backgroundColor: 'rgba(37, 99, 235, 0.12)',
        tension: 0.25,
        pointRadius: 2,
        spanGaps: false,
        fill: true,
      },
    ],
  }
})

const chartOptions = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: { legend: { display: false } },
  scales: { y: { beginAtZero: false } },
}

let pollTimer: number | undefined

function stopPolling() {
  if (pollTimer) window.clearInterval(pollTimer)
  pollTimer = undefined
}

function startPolling() {
  stopPolling()
  pollTimer = window.setInterval(() => {
    if (!paused.value && selected.value) void loadLatest()
  }, 5000)
}

async function loadSources() {
  loadingSources.value = true
  try {
    const params: { communication?: 'online' | 'offline'; search?: string } = {}
    if (communication.value) params.communication = communication.value
    if (search.value.trim()) params.search = search.value.trim()
    const response = await listSources(params)
    sources.value = response.results
    if (!selected.value && response.results.length > 0) {
      selected.value = response.results[0] ?? null
    }
  } catch (error) {
    toast.add({ severity: 'error', summary: 'Fontes', detail: errorMessage(error), life: 4000 })
  } finally {
    loadingSources.value = false
  }
}

async function loadLatest() {
  if (!selected.value) return
  try {
    const response = await latest(selected.value.id)
    latestData.value = response.latest_payload
    latestMessages.value = response.messages
    lastUpdate.value = response.server_time
    pollError.value = ''
  } catch (error) {
    pollError.value = errorMessage(error)
  }
}

async function loadVariables() {
  if (!selected.value) return
  chartError.value = ''
  try {
    const response = await series(selected.value.id, {
      variable: selectedVariable.value || 'temp',
      start: defaultStart(),
      end: new Date().toISOString(),
    })
    numericVariables.value = response.numeric_variables
    if (!selectedVariable.value && response.numeric_variables.length > 0) {
      selectedVariable.value = response.numeric_variables[0] ?? ''
    }
    chartSeries.value = response
  } catch {
    // variável inexistente: a lista é obtida ao carregar o primeiro gráfico válido
  }
}

function defaultStart(): string {
  const date = new Date()
  date.setHours(date.getHours() - 24)
  return date.toISOString()
}

async function loadChart() {
  if (!selected.value || !selectedVariable.value) return
  chartLoading.value = true
  chartError.value = ''
  try {
    chartSeries.value = await series(selected.value.id, {
      variable: selectedVariable.value,
      start: historyStart.value ? new Date(historyStart.value).toISOString() : defaultStart(),
      end: historyEnd.value ? new Date(historyEnd.value).toISOString() : new Date().toISOString(),
    })
    numericVariables.value = chartSeries.value.numeric_variables
  } catch (error) {
    chartError.value = errorMessage(error)
    chartSeries.value = null
  } finally {
    chartLoading.value = false
  }
}

async function loadHistory() {
  if (!selected.value) return
  historyLoading.value = true
  historyError.value = ''
  try {
    const response = await messages(selected.value.id, {
      start: historyStart.value ? new Date(historyStart.value).toISOString() : undefined,
      end: historyEnd.value ? new Date(historyEnd.value).toISOString() : undefined,
      page: historyPage.value,
    })
    historyRows.value = response.results
    historyCount.value = response.count
    selectedMessage.value = null
  } catch (error) {
    historyError.value = errorMessage(error)
  } finally {
    historyLoading.value = false
  }
}

async function selectSource(source: TelemetrySource) {
  selected.value = source
  selectedVariable.value = ''
  chartSeries.value = null
  historyRows.value = []
  historyCount.value = 0
  selectedMessage.value = null
  await loadLatest()
  await loadVariables()
  if (numericVariables.value.length > 0) {
    selectedVariable.value = numericVariables.value[0] ?? ''
    await loadChart()
  }
}

async function openCreate() {
  form.asset = null
  form.topic = ''
  form.variables = ''
  form.offlineAfter = '300'
  formError.value = ''
  showCreate.value = true
}

async function fetchAssetOptions(term: string): Promise<AutocompleteOption[]> {
  const results = await searchAssets(term)
  return results.map((asset) => ({ id: asset.id, label: asset.label, hint: asset.path_names }))
}

async function submitCreate() {
  formError.value = ''
  saving.value = true
  try {
    const created = await createSource({
      asset: form.asset as string,
      topic: form.topic.trim(),
      variables: form.variables
        .split(',')
        .map((item) => item.trim())
        .filter(Boolean),
      offline_after_seconds: Number(form.offlineAfter) || 300,
    })
    showCreate.value = false
    await loadSources()
    await selectSource(created)
    toast.add({ severity: 'success', summary: 'Fonte cadastrada', life: 2500 })
  } catch (error) {
    formError.value = errorMessage(error)
  } finally {
    saving.value = false
  }
}

watch(selected, async (source, previous) => {
  if (source && source.id !== previous?.id) {
    await selectSource(source)
  }
})

watch([search, communication], () => {
  void loadSources()
})

onMounted(async () => {
  await loadSources()
  if (selected.value) await selectSource(selected.value)
  startPolling()
})

onUnmounted(stopPolling)

function formatDateTime(value: string | null): string {
  return value ? new Date(value).toLocaleString('pt-BR') : '—'
}
</script>

<template>
  <div class="stack">
    <div class="page-header">
      <div>
        <h1>Dados de produção</h1>
        <p>Ativos conectados via IIoT, telemetria em tempo real, histórico e gráficos.</p>
      </div>
      <Button
        v-if="canManage"
        label="Nova fonte IIoT"
        icon="pi pi-plus"
        @click="openCreate"
      />
    </div>

    <div class="grid telemetry-grid">
      <section class="card">
        <div class="card__title"><h2>Ativos conectados</h2></div>
        <div class="stack">
          <InputText v-model="search" placeholder="Buscar ativo ou tópico" />
          <Select
            v-model="communication"
            :options="[
              { label: 'Todos', value: '' },
              { label: 'Conectados', value: 'online' },
              { label: 'Sem comunicação', value: 'offline' },
            ]"
            option-label="label"
            option-value="value"
          />
        </div>

        <div v-if="loadingSources" class="muted small" style="margin-top: 0.75rem">Carregando…</div>
        <div v-else-if="sources.length === 0" class="empty-state" style="margin-top: 0.75rem">
          Nenhum ativo conectado via IIoT.
        </div>
        <ul v-else class="section-list" style="margin-top: 0.75rem">
          <li
            v-for="source in sources"
            :key="source.id"
            class="section-item"
            :class="{ 'is-selected': selected?.id === source.id }"
            tabindex="0"
            @click="selected = source"
            @keydown.enter="selected = source"
          >
            <div>
              <strong>{{ source.asset_code }}</strong>
              <div class="small muted">{{ source.asset_name }} · {{ source.topic }}</div>
            </div>
            <span
              class="badge"
              :class="source.is_offline ? 'badge--danger' : 'badge--success'"
            >
              {{ source.is_offline ? 'sem comunicação' : 'conectado' }}
            </span>
          </li>
        </ul>
      </section>

      <div class="stack">
        <section class="card">
          <div class="card__title">
            <h2>Tempo real</h2>
            <div class="row">
              <span class="small muted">Atualizado: {{ formatDateTime(lastUpdate) }}</span>
              <Button
                :label="paused ? 'Retomar' : 'Pausar'"
                :icon="paused ? 'pi pi-play' : 'pi pi-pause'"
                text
                severity="secondary"
                @click="paused = !paused"
              />
            </div>
          </div>

          <Message v-if="pollError" severity="warn" :closable="false">{{ pollError }}</Message>

          <div v-if="!selected" class="empty-state">Selecione um ativo conectado.</div>
          <template v-else>
            <div v-if="latestData" class="stack">
              <pre class="json-viewer">{{ JSON.stringify(latestData, null, 2) }}</pre>
              <div class="row small muted">
                <span>{{ latestMessages.length }} mensagem(ns) recente(s)</span>
              </div>
            </div>
            <div v-else class="empty-state">Nenhum dado recebido deste ativo ainda.</div>
          </template>
        </section>

        <section class="card">
          <div class="card__title"><h2>Gráfico de variáveis</h2></div>
          <div class="filters">
            <div class="field">
              <label for="variable">Variável</label>
              <Select
                input-id="variable"
                v-model="selectedVariable"
                :options="numericVariables"
                placeholder="Selecione"
                @update:model-value="loadChart"
              />
            </div>
            <div class="field">
              <label for="chart-start">Início</label>
              <InputText id="chart-start" v-model="historyStart" type="datetime-local" />
            </div>
            <div class="field">
              <label for="chart-end">Fim</label>
              <InputText id="chart-end" v-model="historyEnd" type="datetime-local" />
            </div>
            <Button label="Atualizar" icon="pi pi-refresh" text severity="secondary" @click="loadChart" />
          </div>

          <Message v-if="chartError" severity="warn" :closable="false">{{ chartError }}</Message>
          <div class="chart-wrap">
            <div v-if="chartLoading" class="muted small">Carregando série…</div>
            <Line v-else-if="chartSeries && chartSeries.points.length > 0" :data="chartData" :options="chartOptions" />
            <div v-else class="empty-state">Selecione uma variável numérica para ver o gráfico.</div>
          </div>
        </section>
      </div>
    </div>

    <section class="card">
      <div class="card__title"><h2>Histórico</h2></div>
      <div class="filters">
        <div class="field">
          <label for="history-start">Data inicial</label>
          <InputText id="history-start" v-model="historyStart" type="datetime-local" />
        </div>
        <div class="field">
          <label for="history-end">Data final</label>
          <InputText id="history-end" v-model="historyEnd" type="datetime-local" />
        </div>
        <Button label="Consultar" icon="pi pi-search" @click="historyPage = 1; loadHistory()" />
      </div>

      <Message v-if="historyError" severity="error" :closable="false">{{ historyError }}</Message>

      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Recebida em</th>
              <th>Situação</th>
              <th>Erro</th>
              <th>Detalhe</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="historyLoading">
              <td colspan="4" class="muted">Carregando histórico…</td>
            </tr>
            <tr v-else-if="historyRows.length === 0">
              <td colspan="4" class="muted">Nenhum registro no período consultado.</td>
            </tr>
            <tr
              v-for="row in historyRows"
              v-else
              :key="row.id"
              class="is-clickable"
              @click="selectedMessage = row"
            >
              <td>{{ formatDateTime(row.received_at) }}</td>
              <td>
                <span
                  class="badge"
                  :class="row.status === 'rejected' ? 'badge--danger' : row.status === 'unlinked' ? 'badge--warning' : 'badge--success'"
                >
                  {{ row.status }}
                </span>
              </td>
              <td class="small muted">{{ row.error || '—' }}</td>
              <td><Button label="Ver JSON" text size="small" severity="secondary" /></td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="row" style="margin-top: 0.75rem">
        <span class="small muted">{{ historyCount }} registro(s)</span>
        <div class="spacer" />
        <Button
          label="Anterior"
          icon="pi pi-chevron-left"
          text
          :disabled="historyPage <= 1"
          @click="historyPage--; loadHistory()"
        />
        <Button
          label="Próxima"
          icon="pi pi-chevron-right"
          icon-pos="right"
          text
          :disabled="historyPage * 20 >= historyCount"
          @click="historyPage++; loadHistory()"
        />
      </div>

      <div v-if="selectedMessage" class="stack" style="margin-top: 0.75rem">
        <h3 class="small">Payload original (JSON)</h3>
        <pre class="json-viewer">{{ JSON.stringify(selectedMessage.payload ?? selectedMessage.raw_payload, null, 2) }}</pre>
      </div>
      <div v-else-if="!selected" class="empty-state" style="margin-top: 0.75rem">
        Selecione um ativo conectado para consultar o histórico.
      </div>
    </section>

    <Dialog v-model:visible="showCreate" header="Nova fonte de telemetria" :modal="true" :style="{ width: '520px' }">
      <Message v-if="formError" severity="error" :closable="false" style="margin-bottom: 1rem">
        {{ formError }}
      </Message>
      <div class="stack">
        <div class="field">
          <label for="telemetry-asset">Ativo</label>
          <AutocompleteField
            input-id="telemetry-asset"
            :model-value="form.asset"
            :search="fetchAssetOptions"
            placeholder="Buscar ativo"
            @update:model-value="form.asset = $event"
          />
        </div>
        <div class="field">
          <label for="topic">Tópico MQTT</label>
          <InputText id="topic" v-model="form.topic" placeholder="cmms/unidade/linha/ativo" />
        </div>
        <div class="field">
          <label for="variables">Variáveis esperadas (separadas por vírgula)</label>
          <InputText id="variables" v-model="form.variables" placeholder="temp, vibracao, rpm" />
        </div>
        <div class="field">
          <label for="offline">Considerar sem comunicação após (segundos)</label>
          <InputText id="offline" v-model="form.offlineAfter" type="number" min="30" />
        </div>
        <div class="actions">
          <Button label="Salvar" icon="pi pi-check" :loading="saving" @click="submitCreate" />
          <Button label="Cancelar" text severity="secondary" @click="showCreate = false" />
        </div>
      </div>
    </Dialog>
  </div>
</template>
