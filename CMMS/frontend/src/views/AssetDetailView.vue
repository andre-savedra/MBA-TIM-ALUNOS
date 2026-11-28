<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Select from 'primevue/select'
import { useToast } from 'primevue/usetoast'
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
import { Line } from 'vue-chartjs'

import { errorMessage } from '@/api/client'
import { deleteAssetPhoto, getAsset, uploadAssetPhoto } from '@/api/inventory'
import { exportTelemetry, listSources, series } from '@/api/telemetry'
import StatusBadge from '@/components/StatusBadge.vue'
import { useAuthStore } from '@/stores/auth'
import type { Asset, TelemetrySeries, TelemetrySource } from '@/types/models'

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Tooltip, Legend, Filler)

const props = defineProps<{ id: string }>()

const router = useRouter()
const toast = useToast()
const auth = useAuthStore()

const asset = ref<Asset | null>(null)
const sources = ref<TelemetrySource[]>([])
const source = ref<TelemetrySource | null>(null)

const loading = ref(false)
const loadingSeries = ref(false)
const exporting = ref(false)
const uploading = ref(false)
const error = ref('')
const chartError = ref('')

const preset = ref('24h')
const customStart = ref('')
const customEnd = ref('')
const variables = ref<string[]>([])
const variable = ref('')
const seriesData = ref<TelemetrySeries | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)

const canManage = computed(() => auth.can('inventory.manage'))

const presets = [
  { label: 'Última hora', value: '1h' },
  { label: 'Últimas 24 horas', value: '24h' },
  { label: 'Últimos 7 dias', value: '7d' },
  { label: 'Últimos 30 dias', value: '30d' },
  { label: 'Período personalizado', value: 'custom' },
]

const range = computed<{ start?: string; end?: string }>(() => {
  if (preset.value === 'custom') {
    return {
      start: customStart.value ? new Date(customStart.value).toISOString() : undefined,
      end: customEnd.value ? new Date(customEnd.value).toISOString() : undefined,
    }
  }
  const minutes: Record<string, number> = { '1h': 60, '24h': 60 * 24, '7d': 60 * 24 * 7, '30d': 60 * 24 * 30 }
  const start = new Date(Date.now() - (minutes[preset.value] ?? 1440) * 60 * 1000)
  return { start: start.toISOString(), end: new Date().toISOString() }
})

const chartData = computed(() => {
  const points = seriesData.value?.points ?? []
  return {
    labels: points.map((point) => new Date(point.timestamp).toLocaleString('pt-BR')),
    datasets: [
      {
        label: variable.value || 'Variável',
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
  scales: {
    x: { ticks: { maxTicksLimit: 6, maxRotation: 0, autoSkip: true } },
    y: { beginAtZero: false },
  },
}

async function loadAsset(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    asset.value = await getAsset(props.id)
    const response = await listSources({ asset: props.id, page_size: 10 })
    sources.value = response.results
    source.value = response.results[0] ?? null
    if (source.value) {
      await loadSeries(true)
    }
  } catch (requestError) {
    error.value = errorMessage(requestError, 'Não foi possível carregar o ativo.')
  } finally {
    loading.value = false
  }
}

async function loadSeries(firstLoad = false): Promise<void> {
  if (!source.value) return

  loadingSeries.value = true
  chartError.value = ''

  try {
    if (preset.value === 'custom' && (!customStart.value || !customEnd.value)) {
      chartError.value = 'Informe data inicial e final para o período personalizado.'
      seriesData.value = null
      return
    }

    // Na primeira carga (ou sem variável escolhida), tenta as variáveis
    // configuradas na fonte, na ordem em que foram cadastradas.
    const configured = source.value.variables ?? []
    const candidates =
      firstLoad || !variable.value
        ? configured.length
          ? configured
          : ['temperatura']
        : [variable.value]

    let result: TelemetrySeries | null = null
    for (const candidate of candidates) {
      try {
        result = await series(source.value.id, {
          variable: candidate,
          start: range.value.start,
          end: range.value.end,
        })
        variable.value = candidate
        break
      } catch {
        // variável ausente ou sem dados: tenta a próxima
      }
    }

    if (!result) {
      seriesData.value = null
      variables.value = []
      return
    }

    seriesData.value = result
    variables.value = result.numeric_variables
    if (!result.numeric_variables.includes(variable.value)) {
      const preferred = configured.find((item) => result?.numeric_variables.includes(item))
      variable.value = preferred ?? result.numeric_variables[0] ?? ''
    }
  } finally {
    loadingSeries.value = false
  }
}

async function exportJson(): Promise<void> {
  if (!source.value || !asset.value) return
  exporting.value = true
  try {
    const blob = await exportTelemetry(source.value.id, range.value)
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `telemetria-${asset.value.code}.json`
    document.body.appendChild(anchor)
    anchor.click()
    anchor.remove()
    URL.revokeObjectURL(url)
    toast.add({
      severity: 'success',
      summary: 'Exportação concluída',
      detail: 'O arquivo JSON foi gerado com os dados do período.',
      life: 3000,
    })
  } catch (requestError) {
    toast.add({
      severity: 'error',
      summary: 'Falha na exportação',
      detail: errorMessage(requestError),
      life: 4000,
    })
  } finally {
    exporting.value = false
  }
}

function chooseFile(): void {
  fileInput.value?.click()
}

async function onFileChange(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return

  uploading.value = true
  try {
    asset.value = await uploadAssetPhoto(props.id, file)
    toast.add({ severity: 'success', summary: 'Foto atualizada', life: 2500 })
  } catch (requestError) {
    toast.add({
      severity: 'error',
      summary: 'Falha no upload',
      detail: errorMessage(requestError),
      life: 4000,
    })
  } finally {
    uploading.value = false
    input.value = ''
  }
}

async function removePhoto(): Promise<void> {
  if (!window.confirm('Remover a foto deste ativo?')) return
  uploading.value = true
  try {
    await deleteAssetPhoto(props.id)
    asset.value = await getAsset(props.id)
    toast.add({ severity: 'success', summary: 'Foto removida', life: 2500 })
  } catch (requestError) {
    toast.add({
      severity: 'error',
      summary: 'Falha ao remover',
      detail: errorMessage(requestError),
      life: 4000,
    })
  } finally {
    uploading.value = false
  }
}

function formatDateTime(value: string | null): string {
  return value ? new Date(value).toLocaleString('pt-BR') : '—'
}

watch(preset, () => {
  if (preset.value !== 'custom') void loadSeries()
})

watch(variable, () => {
  if (variable.value) void loadSeries()
})

onMounted(loadAsset)
</script>

<template>
  <div class="stack">
    <div class="page-header">
      <div>
        <div class="row">
          <h1>{{ asset?.name ?? 'Ativo' }}</h1>
          <span v-if="asset" class="badge">{{ asset.code }}</span>
          <StatusBadge v-if="asset" :status="asset.status" />
        </div>
        <p v-if="asset">{{ asset.full_path }}</p>
      </div>
      <Button label="Voltar ao inventário" icon="pi pi-arrow-left" text severity="secondary" @click="router.push({ name: 'inventory' })" />
    </div>

    <Message v-if="error" severity="error" :closable="false">{{ error }}</Message>

    <div v-if="loading" class="card muted">Carregando ativo…</div>

    <div v-else-if="asset" class="grid asset-grid">
      <div class="stack">
        <section class="card">
          <div class="card__title"><h2>Foto do ativo</h2></div>
          <div class="asset-photo">
            <img v-if="asset.has_photo && asset.photo_url" :src="asset.photo_url" :alt="`Foto de ${asset.name}`" />
            <div v-else class="asset-photo__placeholder">
              <i class="pi pi-image" aria-hidden="true" />
              <span>Nenhuma foto cadastrada</span>
            </div>
          </div>

          <div v-if="canManage" class="actions" style="margin-top: 0.75rem">
            <input
              ref="fileInput"
              type="file"
              accept="image/*"
              style="display: none"
              @change="onFileChange"
            />
            <Button
              :label="asset.has_photo ? 'Trocar foto' : 'Adicionar foto'"
              icon="pi pi-upload"
              severity="secondary"
              :loading="uploading"
              @click="chooseFile"
            />
            <Button
              v-if="asset.has_photo"
              label="Remover"
              icon="pi pi-trash"
              text
              severity="danger"
              :disabled="uploading"
              @click="removePhoto"
            />
          </div>
          <small class="muted small">JPG ou PNG, até 5 MB.</small>
        </section>

        <section class="card">
          <div class="card__title"><h2>Dados do ativo</h2></div>
          <dl class="stack small" style="margin: 0">
            <div><strong>Unidade:</strong> {{ asset.plant_unit_name }}</div>
            <div><strong>Departamento:</strong> {{ asset.department_name }}</div>
            <div><strong>Linha:</strong> {{ asset.line_name }}</div>
            <div><strong>Tipo:</strong> {{ asset.asset_type || '—' }}</div>
            <div><strong>Situação:</strong> {{ asset.status_display }}</div>
            <div><strong>Subativos:</strong> {{ asset.children_count }}</div>
          </dl>
        </section>
      </div>

      <section class="card">
        <div class="card__title">
          <h2>Dados MQTT recebidos</h2>
          <div class="row">
            <span
              v-if="source"
              class="badge"
              :class="source.is_offline ? 'badge--danger' : 'badge--success'"
            >
              {{ source.is_offline ? 'sem comunicação' : 'conectado' }}
            </span>
            <Button
              v-if="source"
              label="Exportar JSON"
              icon="pi pi-download"
              severity="secondary"
              :loading="exporting"
              @click="exportJson"
            />
          </div>
        </div>

        <div v-if="!source" class="empty-state">
          Nenhuma fonte IIoT configurada para este ativo.
        </div>

        <template v-else>
          <div class="row small muted" style="margin-bottom: 0.75rem">
            <span><strong>Tópico:</strong> {{ source.topic }}</span>
            <span>·</span>
            <span>Última mensagem: {{ formatDateTime(source.last_message_at) }}</span>
          </div>

          <div class="filters">
            <div class="field">
              <label for="period">Período</label>
              <Select
                input-id="period"
                v-model="preset"
                :options="presets"
                option-label="label"
                option-value="value"
              />
            </div>
            <div v-if="preset === 'custom'" class="field">
              <label for="start">Início</label>
              <InputText id="start" v-model="customStart" type="datetime-local" />
            </div>
            <div v-if="preset === 'custom'" class="field">
              <label for="end">Fim</label>
              <InputText id="end" v-model="customEnd" type="datetime-local" />
            </div>
            <div class="field">
              <label for="variable">Variável</label>
              <Select
                input-id="variable"
                v-model="variable"
                :options="variables"
                placeholder="Selecione"
              />
            </div>
            <Button
              v-if="preset === 'custom'"
              label="Aplicar"
              icon="pi pi-search"
              @click="loadSeries()"
            />
          </div>

          <Message v-if="chartError" severity="warn" :closable="false">{{ chartError }}</Message>

          <div class="chart-wrap asset-chart">
            <div v-if="loadingSeries" class="muted small">Carregando dados…</div>
            <Line
              v-else-if="seriesData && seriesData.points.length > 0"
              :data="chartData"
              :options="chartOptions"
            />
            <div v-else class="empty-state">
              Nenhum dado recebido no período selecionado.
            </div>
          </div>
        </template>
      </section>
    </div>
  </div>
</template>
