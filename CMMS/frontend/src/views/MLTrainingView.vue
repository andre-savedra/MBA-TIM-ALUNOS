<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import Button from 'primevue/button'

import PageHeader from '@/components/PageHeader.vue'
import MlDatasetStep from '@/components/ml/MlDatasetStep.vue'
import MlDeployStep from '@/components/ml/MlDeployStep.vue'
import MlStepNav from '@/components/ml/MlStepNav.vue'
import MlTrainingStep from '@/components/ml/MlTrainingStep.vue'
import MlVariablesStep from '@/components/ml/MlVariablesStep.vue'
import { apiErrorMessage } from '@/api/http'
import {
  createModel,
  deleteModel,
  deployModel,
  downloadEdgePackage,
  fetchDataset,
  fetchEvents,
  getModel,
  importDataset,
  listModels,
  type EdgeSystem,
  type MlDataset,
  type MlDeployPayload,
  type MlEvent,
  type MlModel,
  type MlModelPayload,
  type MlOrigin,
} from '@/api/ml'
import { fetchSourcesGrouped } from '@/api/telemetry'
import type { TelemetryGrouped } from '@/api/types'
import {
  dateInputToIso,
  defaultSelectedVariables,
  localDateString,
  sortIso,
} from '@/components/ml/series'
import type { MlAssetOption } from '@/components/ml/types'
import { useAuthStore } from '@/stores/auth'
import { useNotificationsStore } from '@/stores/notifications'

const route = useRoute()
const auth = useAuthStore()
const notifications = useNotificationsStore()

const canManage = computed(() => auth.can('telemetry.manage'))

const steps = [
  { id: 1, label: 'Dados' },
  { id: 2, label: 'Variáveis e falhas' },
  { id: 3, label: 'Treino' },
  { id: 4, label: 'Implantação' },
]

const step = ref(1)
const grouped = ref<TelemetryGrouped | null>(null)
const loadingSources = ref(false)
const assetOptions = ref<MlAssetOption[]>([])
const selectedAsset = ref('')

const origin = ref<MlOrigin>('history')
const startDate = ref(localDateString(-7))
const endDate = ref(localDateString(0))
const importFile = ref<File | null>(null)
const dataset = ref<MlDataset | null>(null)
const datasetOrigin = ref<MlOrigin>('history')
const datasetSourceId = ref<string | null>(null)
const datasetLoading = ref(false)
const datasetError = ref('')

const selectedVariables = ref<string[]>([])
const marks = ref<string[]>([])
const markMode = ref<'point' | 'range'>('point')
const sameScale = ref(false)

const trainName = ref('')
const persistence = ref(3)
const maxGap = ref(30)
const training = ref(false)
const trainingError = ref('')

const model = ref<MlModel | null>(null)
const models = ref<MlModel[]>([])
const events = ref<MlEvent[]>([])
const eventsLoading = ref(false)
const deployError = ref('')
const savingDeploy = ref(false)
const downloadingEdge = ref(false)
const now = ref(Date.now())
const deleting = ref(false)

let pollTimer: ReturnType<typeof setInterval> | undefined

const currentAsset = computed(
  () => assetOptions.value.find((option) => option.value === selectedAsset.value) ?? null,
)
const noSources = computed(() => !loadingSources.value && assetOptions.value.length === 0)
const marksSet = computed(() => new Set(marks.value))
const numericVariables = computed(
  () => dataset.value?.variables.filter((variable) => variable.numeric) ?? [],
)
const normalCount = computed(
  () =>
    dataset.value?.readings.filter((reading) => !marksSet.value.has(reading.t)).length ?? 0,
)
const canLoad = computed(() => {
  if (origin.value === 'import') return Boolean(importFile.value) && !datasetLoading.value
  return Boolean(currentAsset.value) && !datasetLoading.value
})
const maxStep = computed(() => {
  if (model.value || models.value.length > 0) return 4
  if (dataset.value) return 3
  return 1
})
const blockers = computed(() => {
  if (!dataset.value) return 'Carregue os dados de um ativo para treinar um novo modelo.'
  if (numericVariables.value.length === 0) return 'Nenhuma variável numérica disponível nos dados carregados.'
  if (selectedVariables.value.length === 0) return 'Selecione ao menos uma variável numérica.'
  if (normalCount.value < 20) {
    return `São necessárias ao menos 20 leituras normais para treinar (há ${normalCount.value}).`
  }
  return ''
})

function goStep(target: number): void {
  if (target < 1 || target > maxStep.value) return
  step.value = target
}

async function loadSources(): Promise<void> {
  loadingSources.value = true
  try {
    grouped.value = await fetchSourcesGrouped()
    const items = [...grouped.value.connected, ...grouped.value.disconnected]
    const seen = new Set<string>()
    const options: MlAssetOption[] = []
    for (const source of items) {
      if (seen.has(source.asset)) continue
      seen.add(source.asset)
      options.push({
        label: `${source.asset_name} (${source.asset_code})`,
        value: source.asset,
        name: source.asset_name,
        code: source.asset_code,
        source,
      })
    }
    assetOptions.value = options
    const requested = typeof route.query.asset === 'string' ? route.query.asset : ''
    const preferred = requested || selectedAsset.value
    if (preferred && options.some((option) => option.value === preferred)) {
      selectedAsset.value = preferred
    } else if (!selectedAsset.value && options.length > 0) {
      selectedAsset.value = options[0].value
    }
  } catch (error) {
    notifications.error('Falha ao carregar ativos com fonte MQTT', apiErrorMessage(error))
  } finally {
    loadingSources.value = false
  }
}

async function loadModels(assetId = selectedAsset.value): Promise<void> {
  if (!assetId) {
    models.value = []
    return
  }
  try {
    const page = await listModels(assetId)
    models.value = page.results
  } catch (error) {
    notifications.error('Falha ao carregar modelos do ativo', apiErrorMessage(error))
  }
}

async function loadEvents(modelId: string, silent = false): Promise<void> {
  eventsLoading.value = true
  try {
    const response = await fetchEvents(modelId)
    events.value = response.results
  } catch (error) {
    if (!silent) notifications.error('Falha ao carregar eventos do detector', apiErrorMessage(error))
  } finally {
    eventsLoading.value = false
  }
}

function buildReadings(): Array<{ t: string; v: Record<string, number> }> {
  const variables = selectedVariables.value
  const readings = dataset.value?.readings ?? []
  return readings.map((reading) => {
    const values: Record<string, number> = {}
    for (const name of variables) {
      const value = reading.v[name]
      if (typeof value === 'number' && Number.isFinite(value)) values[name] = value
    }
    return { t: reading.t, v: values }
  })
}

async function loadData(): Promise<void> {
  if (!canLoad.value) return
  datasetError.value = ''
  datasetLoading.value = true
  try {
    let result: MlDataset
    if (origin.value === 'import') {
      if (!importFile.value) {
        datasetError.value = 'Selecione um arquivo JSON com as leituras.'
        return
      }
      result = await importDataset(importFile.value)
      datasetOrigin.value = 'import'
      datasetSourceId.value = null
    } else {
      const asset = currentAsset.value
      if (!asset) return
      result = await fetchDataset(asset.source.id, {
        start: dateInputToIso(startDate.value),
        end: dateInputToIso(endDate.value, true),
      })
      datasetOrigin.value = 'history'
      datasetSourceId.value = asset.source.id
    }
    dataset.value = result
    selectedVariables.value = defaultSelectedVariables(result.variables)
    marks.value = []
    markMode.value = 'point'
    sameScale.value = false
    model.value = null
    events.value = []
    trainingError.value = ''
    deployError.value = ''
    const assetName = result.asset?.name ?? currentAsset.value?.name ?? 'ativo'
    trainName.value = `Detector ${assetName}`
    step.value = 2
    notifications.success('Dados carregados', `${result.count} leitura(s) prontas para o treino.`)
  } catch (error) {
    datasetError.value = apiErrorMessage(error)
    notifications.error('Falha ao carregar dados para treino', datasetError.value)
  } finally {
    datasetLoading.value = false
  }
}

async function train(): Promise<void> {
  if (!canManage.value || !dataset.value || training.value) return
  if (selectedVariables.value.length === 0 || normalCount.value < 20) return
  training.value = true
  trainingError.value = ''
  try {
    const asset = currentAsset.value ?? {
      value: dataset.value.asset?.id ?? '',
      name: dataset.value.asset?.name ?? 'ativo',
    }
    const payload: MlModelPayload = {
      name: trainName.value.trim() || `Detector ${asset.name}`,
      asset: asset.value,
      source: datasetOrigin.value === 'history' ? datasetSourceId.value : null,
      origin: datasetOrigin.value,
      variables: [...selectedVariables.value],
      failures_marked: sortIso(marks.value),
      persistence: Math.max(1, Number(persistence.value) || 1),
      max_gap_minutes: Math.max(1, Number(maxGap.value) || 1),
      readings: buildReadings(),
    }
    const start = dataset.value.range?.start
    const end = dataset.value.range?.end
    if (start) payload.start = start
    if (end) payload.end = end
    const created = await createModel(payload)
    model.value = created
    trainName.value = created.name
    persistence.value = created.persistence
    maxGap.value = created.max_gap_minutes
    notifications.success(
      'Modelo treinado',
      `Limiar ${created.metrics.threshold.toLocaleString('pt-BR', { maximumFractionDigits: 2 })} · ${created.metrics.failures_detected}/${created.metrics.failures_marked} falha(s) detectada(s).`,
    )
    await loadModels()
    await loadEvents(created.id)
  } catch (error) {
    trainingError.value = apiErrorMessage(error)
    notifications.error('Falha ao treinar o modelo', trainingError.value)
  } finally {
    training.value = false
  }
}

async function deploy(payload: MlDeployPayload): Promise<void> {
  if (!model.value || !canManage.value) return
  savingDeploy.value = true
  deployError.value = ''
  try {
    const updated = await deployModel(model.value.id, payload)
    model.value = updated
    persistence.value = updated.persistence
    maxGap.value = updated.max_gap_minutes
    const message =
      payload.deployment === 'background'
        ? 'Detector ativado em background no CMMS'
        : payload.deployment === 'edge'
          ? 'Detector ativado no edge computing'
          : 'Detector desativado'
    notifications.success(message)
    await loadModels()
    await loadEvents(updated.id)
  } catch (error) {
    deployError.value = apiErrorMessage(error)
    notifications.error('Falha ao alterar a implantação', deployError.value)
  } finally {
    savingDeploy.value = false
  }
}

async function download(system: EdgeSystem): Promise<void> {
  if (!model.value || !canManage.value) return
  const modelId = model.value.id
  downloadingEdge.value = true
  deployError.value = ''
  try {
    await downloadEdgePackage(modelId, system)
    let prefix = model.value.edge?.api_key_prefix ?? ''
    try {
      const refreshed = await getModel(modelId)
      model.value = refreshed
      prefix = refreshed.edge?.api_key_prefix ?? prefix
    } catch {
      // O download já foi concluído; o prefixo é apenas informativo.
    }
    notifications.success(
      `Pacote cmms-edge-${system}.zip gerado`,
      prefix ? `Chave de API do edge: ${prefix}…` : undefined,
    )
  } catch (error) {
    deployError.value = apiErrorMessage(error)
    notifications.error('Falha ao gerar o pacote edge', deployError.value)
  } finally {
    downloadingEdge.value = false
  }
}

function openModel(item: MlModel): void {
  model.value = item
  trainName.value = item.name
  persistence.value = item.persistence
  maxGap.value = item.max_gap_minutes
  deployError.value = ''
  step.value = 3
  void loadEvents(item.id)
}

async function confirmDelete(item: MlModel): Promise<void> {
  deleting.value = true
  try {
    await deleteModel(item.id)
    notifications.success('Modelo excluído')
    if (model.value?.id === item.id) {
      model.value = null
      events.value = []
    }
    await loadModels()
  } catch (error) {
    notifications.error('Falha ao excluir o modelo', apiErrorMessage(error))
  } finally {
    deleting.value = false
  }
}

async function refreshRuntime(): Promise<void> {
  now.value = Date.now()
  if (!model.value) return
  const currentId = model.value.id
  try {
    const fresh = await getModel(currentId)
    if (model.value?.id === currentId) model.value = fresh
  } catch {
    // O painel mantém o último estado conhecido em caso de falha de rede.
  }
  if (model.value?.deployment !== 'none') void loadEvents(currentId, true)
}

async function refreshAll(): Promise<void> {
  await loadSources()
  await loadModels()
  if (model.value) {
    const currentId = model.value.id
    try {
      model.value = await getModel(currentId)
    } catch {
      // Mantém o modelo atual se a atualização falhar.
    }
    await loadEvents(currentId, true)
  }
}

watch(selectedAsset, (assetId) => {
  void loadModels(assetId)
})

onMounted(async () => {
  await loadSources()
  pollTimer = setInterval(() => {
    void refreshRuntime()
  }, 5000)
})

onBeforeUnmount(() => {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = undefined
  }
})
</script>

<template>
  <div>
    <PageHeader
      title="Machine Learning"
      subtitle="Treine, avalie e implante o detector de anomalias dos ativos monitorados via MQTT."
    >
      <template #actions>
        <Button label="Atualizar" icon="pi pi-refresh" outlined @click="refreshAll" />
      </template>
    </PageHeader>

    <div v-if="!canManage" class="alert info" data-test="readonly-notice">
      <i class="pi pi-lock"></i>
      Perfil somente leitura: você pode consultar dados, modelos e eventos, mas não pode treinar,
      implantar ou baixar pacotes edge.
    </div>

    <MlStepNav :step="step" :steps="steps" :max-step="maxStep" @select="goStep" />

    <MlDatasetStep
      v-if="step === 1"
      v-model:selected-asset="selectedAsset"
      v-model:origin="origin"
      v-model:start-date="startDate"
      v-model:end-date="endDate"
      v-model:file="importFile"
      :asset-options="assetOptions"
      :dataset="dataset"
      :loading-sources="loadingSources"
      :loading="datasetLoading"
      :error="datasetError"
      :can-load="canLoad"
      :no-sources="noSources"
      @load="loadData"
    />

    <MlVariablesStep
      v-else-if="step === 2 && dataset"
      v-model:selected="selectedVariables"
      v-model:marks="marks"
      v-model:mark-mode="markMode"
      v-model:same-scale="sameScale"
      :dataset="dataset"
    />

    <MlTrainingStep
      v-else-if="step === 3"
      v-model:name="trainName"
      v-model:persistence="persistence"
      v-model:max-gap="maxGap"
      :model="model"
      :training="training"
      :error="trainingError"
      :can-manage="canManage"
      :selected-count="selectedVariables.length"
      :normal-count="normalCount"
      :blockers="blockers"
      @train="train"
      @deploy="goStep(4)"
    />

    <MlDeployStep
      v-else-if="step === 4"
      :model="model"
      :models="models"
      :events="events"
      :events-loading="eventsLoading"
      :saving="savingDeploy"
      :downloading="downloadingEdge"
      :deleting="deleting"
      :error="deployError"
      :can-manage="canManage"
      :now="now"
      @deploy="deploy"
      @download="download"
      @open="openModel"
      @remove="confirmDelete"
    />
  </div>
</template>
