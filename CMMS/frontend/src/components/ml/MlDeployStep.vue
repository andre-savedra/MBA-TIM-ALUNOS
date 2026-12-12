<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import Button from 'primevue/button'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Select from 'primevue/select'

import EmptyState from '@/components/EmptyState.vue'
import type { EdgeSystem, MlDeployPayload, MlEvent, MlModel } from '@/api/ml'
import { formatDateTime } from './series'

const props = defineProps<{
  model: MlModel | null
  models: MlModel[]
  events: MlEvent[]
  eventsLoading: boolean
  saving: boolean
  downloading: boolean
  deleting: boolean
  error: string
  canManage: boolean
  now: number
}>()

const emit = defineEmits<{
  deploy: [payload: MlDeployPayload]
  download: [system: EdgeSystem]
  open: [model: MlModel]
  remove: [model: MlModel]
}>()

const DEFAULT_BROKER = '127.0.0.1:1883'
const systemOptions: Array<{ label: string; value: EdgeSystem }> = [
  { label: 'Windows', value: 'windows' },
  { label: 'macOS', value: 'mac' },
]

const edgeBroker = ref(DEFAULT_BROKER)
const edgeTopic = ref('')
const edgeSystem = ref<EdgeSystem>('windows')
const deleteTarget = ref<MlModel | null>(null)
const deleteVisible = ref(false)

// Sincroniza os campos apenas quando OUTRO modelo é aberto. O painel atualiza o
// modelo a cada 5 s; observar o objeto inteiro apagava o que o usuário digitava.
let syncedModelId: string | null = null
watch(
  () => props.model?.id ?? null,
  (id) => {
    const current = props.model
    if (!id || !current || id === syncedModelId) return
    syncedModelId = id
    edgeBroker.value = current.edge?.broker_url || DEFAULT_BROKER
    edgeTopic.value = current.edge?.topic || current.source_topic || ''
  },
  { immediate: true },
)

const deploymentLabel = computed(() => {
  const value = props.model?.deployment ?? 'none'
  if (value === 'background') return 'Background no CMMS'
  if (value === 'edge') return 'Edge computing'
  return 'Não implantado'
})

const backgroundActive = computed(() => props.model?.deployment === 'background')
const edgeActive = computed(() => props.model?.deployment === 'edge')
const apiKeyPrefix = computed(() => props.model?.edge?.api_key_prefix ?? '')
const runtime = computed(() => props.model?.runtime ?? null)

const edgeStatus = computed(() => {
  const status = props.model?.edge?.status ?? {}
  const connected = status.connected === true
  const hostname = typeof status.hostname === 'string' ? status.hostname : ''
  const computer = typeof status.computer === 'string' ? status.computer : ''
  const messages = typeof status.messages === 'number' ? status.messages : 0
  return { connected, computer: hostname || computer || '—', messages }
})

const edgeOnline = computed(() => {
  const last = props.model?.edge?.last_contact_at
  if (!last) return false
  const timestamp = new Date(last).getTime()
  if (Number.isNaN(timestamp)) return false
  return props.now - timestamp < 30000
})

function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return value.toLocaleString('pt-BR', { maximumFractionDigits: 2 })
}

function toggleBackground(): void {
  if (!props.model || !props.canManage) return
  emit('deploy', {
    deployment: backgroundActive.value ? 'none' : 'background',
    persistence: props.model.persistence,
    max_gap_minutes: props.model.max_gap_minutes,
  })
}

function activateEdge(): void {
  if (!props.model || !props.canManage) return
  emit('deploy', {
    deployment: 'edge',
    persistence: props.model.persistence,
    max_gap_minutes: props.model.max_gap_minutes,
    edge: {
      broker_url: edgeBroker.value.trim(),
      topic: edgeTopic.value.trim(),
    },
  })
}

function disableEdge(): void {
  if (!props.model || !props.canManage) return
  emit('deploy', {
    deployment: 'none',
    persistence: props.model.persistence,
    max_gap_minutes: props.model.max_gap_minutes,
  })
}

function requestDownload(): void {
  if (!props.model || !props.canManage) return
  emit('download', edgeSystem.value)
}

function askDelete(item: MlModel): void {
  deleteTarget.value = item
  deleteVisible.value = true
}

function confirmDelete(): void {
  if (!deleteTarget.value) return
  emit('remove', deleteTarget.value)
  deleteVisible.value = false
  deleteTarget.value = null
}
</script>

<template>
  <div data-test="step-deploy">
    <section class="card">
      <div class="card-title">
        <div>
          <h3>4 · Implantação</h3>
          <span class="hint">
            Execute o detector no backend do CMMS ou em um gateway local (edge computing).
          </span>
        </div>
        <span class="badge" :class="model?.deployment === 'none' ? 'neutral' : 'ontime'">
          {{ deploymentLabel }}
        </span>
      </div>

      <div v-if="error" class="alert error" data-test="deploy-error">{{ error }}</div>

      <div class="detail-grid mt-4">
        <div class="ml-deploy-card">
          <div class="card-title">
            <h3 style="font-size: 0.95rem">Background no CMMS</h3>
            <span class="badge" :class="backgroundActive ? 'ontime' : 'neutral'">
              {{ backgroundActive ? 'Ativo' : 'Inativo' }}
            </span>
          </div>
          <p class="muted" style="font-size: 0.84rem; margin-top: 0">
            O backend avalia cada leitura recebida via MQTT, sem depender do navegador aberto, e
            abre ordens de manutenção quando o desvio persiste.
          </p>
          <div class="flex gap-2 align-center flex-wrap">
            <Button
              :label="backgroundActive ? 'Desativar' : 'Ativar'"
              :icon="backgroundActive ? 'pi pi-stop-circle' : 'pi pi-play-circle'"
              data-test="deploy-background"
              :loading="saving"
              :disabled="!model || !canManage"
              @click="toggleBackground"
            />
            <span v-if="model" class="hint muted">
              Persistência {{ model.persistence }} · lacuna máxima {{ model.max_gap_minutes }} min
            </span>
          </div>
          <div v-if="!canManage" class="alert info mt-2">
            Seu perfil não pode alterar a implantação.
          </div>
        </div>

        <div class="ml-deploy-card">
          <div class="card-title">
            <h3 style="font-size: 0.95rem">Edge computing</h3>
            <span class="badge" :class="edgeActive ? 'ontime' : 'neutral'">
              {{ edgeActive ? 'Edge ativo' : 'Edge inativo' }}
            </span>
          </div>
          <div class="field">
            <label for="ml-edge-broker">Broker MQTT local (host:porta)</label>
            <InputText
              id="ml-edge-broker"
              v-model="edgeBroker"
              placeholder="127.0.0.1:1883"
              data-test="edge-broker"
              :disabled="!canManage"
            />
            <small class="muted">
              Broker no computador do edge, via TCP. Ex.: <code>127.0.0.1:1883</code>.
            </small>
          </div>
          <div class="field mt-2">
            <label for="ml-edge-topic">Tópico</label>
            <InputText
              id="ml-edge-topic"
              v-model="edgeTopic"
              :placeholder="model?.source_topic ?? 'fabrica/linha/ativo'"
              data-test="edge-topic"
              :disabled="!canManage"
            />
          </div>
          <div class="field mt-2">
            <label for="ml-edge-system">Sistema do pacote</label>
            <Select
              id="ml-edge-system"
              v-model="edgeSystem"
              :options="systemOptions"
              option-label="label"
              option-value="value"
              data-test="edge-system"
              :disabled="!canManage"
            />
          </div>
          <div class="flex gap-2 align-center flex-wrap mt-2">
            <Button
              label="Baixar pacote edge"
              icon="pi pi-download"
              data-test="download-edge"
              :loading="downloading"
              :disabled="!model || !canManage || !edgeActive"
              @click="requestDownload"
            />
            <Button
              v-if="!edgeActive"
              label="Ativar edge"
              icon="pi pi-server"
              outlined
              data-test="deploy-edge"
              :loading="saving"
              :disabled="!model || !canManage || !edgeBroker.trim() || !edgeTopic.trim()"
              @click="activateEdge"
            />
            <Button
              v-else
              label="Desativar edge"
              icon="pi pi-stop-circle"
              outlined
              data-test="deploy-edge-off"
              :loading="saving"
              :disabled="!model || !canManage"
              @click="disableEdge"
            />
          </div>
          <div v-if="apiKeyPrefix" class="code-value mt-2" data-test="edge-key">
            Chave de API do edge: <strong>{{ apiKeyPrefix }}…</strong>
          </div>
          <p v-else-if="!edgeActive" class="hint muted" style="margin: 8px 0 0">
            Ative o edge para gerar o pacote e a chave de API.
          </p>
          <p v-else class="hint muted" style="margin: 8px 0 0">
            O pacote inclui a chave de API do edge. Gere o pacote para exibi-la.
          </p>
        </div>
      </div>
    </section>

    <section class="card mt-4">
      <div class="card-title">
        <h3>Funcionamento agora</h3>
        <span class="hint">
          Atualizado a cada 5 s
          <i class="pi pi-spin pi-spinner" style="margin-left: 6px"></i>
        </span>
      </div>
      <div v-if="!model" class="mt-2">
        <EmptyState
          message="Nenhum modelo carregado."
          hint="Treine um modelo ou abra um modelo existente na lista abaixo."
          icon="pi pi-microchip"
        />
      </div>
      <template v-else>
        <div class="filters-grid grid-3">
          <div class="field">
            <label>Implantação</label>
            <span>{{ deploymentLabel }}</span>
          </div>
          <div class="field">
            <label>Último score</label>
            <span>
              {{ formatNumber(runtime?.last_score) }}
              <span
                v-if="runtime?.last_status"
                class="badge"
                :class="runtime.last_status === 'anomalia' ? 'overdue' : 'ontime'"
              >
                {{ runtime.last_status }}
              </span>
            </span>
          </div>
          <div class="field">
            <label>Leituras anômalas consecutivas</label>
            <span>{{ runtime?.consecutive ?? 0 }} / {{ model.persistence }}</span>
          </div>
          <div class="field">
            <label>Leituras avaliadas</label>
            <span>{{ runtime?.evaluated ?? 0 }}</span>
          </div>
          <div class="field">
            <label>Última leitura</label>
            <span>{{ formatDateTime(runtime?.last_reading_at) }}</span>
          </div>
          <div v-if="model.deployment === 'edge'" class="field">
            <label>Heartbeat do edge</label>
            <span>
              <span class="badge" :class="edgeOnline ? 'ontime' : 'overdue'">
                {{ edgeOnline ? 'Online' : 'Offline' }}
              </span>
              <small class="muted" style="display: block">
                {{ formatDateTime(model.edge?.last_contact_at) }}
              </small>
            </span>
          </div>
        </div>

        <div v-if="model.deployment === 'edge'" class="filters-grid grid-3 mt-4">
          <div class="field">
            <label>Computador do edge</label>
            <span>{{ edgeStatus.computer }}</span>
          </div>
          <div class="field">
            <label>Conectado ao broker</label>
            <span>{{ edgeStatus.connected ? 'Sim' : 'Não' }}</span>
          </div>
          <div class="field">
            <label>Mensagens processadas</label>
            <span>{{ edgeStatus.messages }}</span>
          </div>
        </div>
        <div v-if="model.deployment === 'none'" class="alert info mt-2">
          O detector está treinado, mas não está sendo executado. Ative o background ou o edge
          para avaliar novas leituras.
        </div>
      </template>
    </section>

    <section class="card mt-4">
      <div class="card-title">
        <h3>Ordens abertas pelo detector</h3>
        <span class="hint">{{ events.length }} evento(s)</span>
      </div>
      <div class="table-wrap">
        <DataTable
          :value="events"
          :loading="eventsLoading"
          data-key="id"
          size="small"
          responsive-layout="scroll"
        >
          <Column header="Instante" style="width: 170px">
            <template #body="{ data: row }">{{ formatDateTime(row.reading_at) }}</template>
          </Column>
          <Column header="Score" style="width: 90px">
            <template #body="{ data: row }">{{ formatNumber(row.score) }}</template>
          </Column>
          <Column header="Limiar" style="width: 90px">
            <template #body="{ data: row }">{{ formatNumber(row.threshold) }}</template>
          </Column>
          <Column header="Origem" style="width: 120px">
            <template #body="{ data: row }">
              <span class="badge neutral">{{ row.origin === 'edge' ? 'Edge' : 'Background' }}</span>
            </template>
          </Column>
          <Column header="Ordem">
            <template #body="{ data: row }">
              <RouterLink
                v-if="row.order"
                :to="{ name: 'order-detail', params: { id: row.order.id } }"
              >
                #{{ row.order.number }}
              </RouterLink>
              <span v-else class="muted">—</span>
            </template>
          </Column>
          <Column header="Situação" style="width: 130px">
            <template #body="{ data: row }">
              <span class="badge" :class="row.order_created ? 'soon' : 'neutral'">
                {{ row.order_created ? 'Criada agora' : 'Já existia' }}
              </span>
            </template>
          </Column>
          <template #empty>
            <EmptyState
              message="Nenhuma ordem aberta pelo detector até agora."
              icon="pi pi-inbox"
            />
          </template>        </DataTable>
      </div>
    </section>

    <section class="card mt-4" data-test="models-panel">
      <div class="card-title">
        <h3>Modelos do ativo</h3>
        <span class="hint">{{ models.length }} modelo(s)</span>
      </div>
      <div class="table-wrap">
        <DataTable :value="models" data-key="id" size="small" responsive-layout="scroll">
          <Column header="Modelo">
            <template #body="{ data: row }">
              <strong>{{ row.name }}</strong>
              <small class="muted" style="display: block">
                {{ row.origin === 'import' ? 'Importado' : 'Histórico' }} ·
                {{ row.variables.length }} variável(is)
              </small>
            </template>
          </Column>
          <Column header="Implantação" style="width: 160px">
            <template #body="{ data: row }">
              <span class="badge" :class="row.deployment === 'none' ? 'neutral' : 'ontime'">
                {{
                  row.deployment === 'background'
                    ? 'Background'
                    : row.deployment === 'edge'
                      ? 'Edge'
                      : 'Nenhuma'
                }}
              </span>
            </template>
          </Column>
          <Column header="Limiar" style="width: 100px">
            <template #body="{ data: row }">{{ formatNumber(row.metrics?.threshold) }}</template>
          </Column>
          <Column header="Criado em" style="width: 170px">
            <template #body="{ data: row }">{{ formatDateTime(row.created_at) }}</template>
          </Column>
          <Column header="" style="width: 170px">
            <template #body="{ data: row }">
              <div class="table-actions">
                <Button
                  label="Abrir"
                  icon="pi pi-folder-open"
                  text
                  size="small"
                  data-test="open-model"
                  @click="emit('open', row)"
                />
                <Button
                  label="Excluir"
                  icon="pi pi-trash"
                  text
                  size="small"
                  severity="danger"
                  data-test="delete-model"
                  :disabled="!canManage"
                  @click="askDelete(row)"
                />
              </div>
            </template>
          </Column>
          <template #empty>
            <EmptyState message="Nenhum modelo treinado para este ativo." hint="Conclua o passo 3 para treinar o primeiro modelo." />
          </template>
        </DataTable>
      </div>
    </section>

    <Dialog
      v-model:visible="deleteVisible"
      header="Excluir modelo"
      modal
      :style="{ width: '440px' }"
    >
      <p class="muted" style="margin-top: 0">
        Excluir o modelo <strong>{{ deleteTarget?.name }}</strong>? O histórico de ordens abertas
        pelo detector é preservado.
      </p>
      <div class="flex gap-2">
        <Button
          label="Excluir"
          icon="pi pi-trash"
          severity="danger"
          :loading="deleting"
          data-test="confirm-delete"
          @click="confirmDelete"
        />
        <Button label="Cancelar" text @click="deleteVisible = false" />
      </div>
    </Dialog>
  </div>
</template>

<style scoped>
.ml-deploy-card {
  border: 1px solid var(--cmms-border);
  border-radius: 12px;
  padding: 14px;
}
</style>
