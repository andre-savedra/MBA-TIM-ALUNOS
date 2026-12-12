<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Button from 'primevue/button'
import Dialog from 'primevue/dialog'
import InputNumber from 'primevue/inputnumber'
import Select from 'primevue/select'
import Textarea from 'primevue/textarea'

import DueBadge from '@/components/DueBadge.vue'
import EmptyState from '@/components/EmptyState.vue'
import StatusTag from '@/components/StatusTag.vue'
import { getOrder, orderAction, type OrderAction } from '@/api/orders'
import { apiErrorMessage } from '@/api/http'
import { fetchDirectory, type DirectoryUser } from '@/api/users'
import type { Order } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { useNotificationsStore } from '@/stores/notifications'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const notifications = useNotificationsStore()

const order = ref<Order | null>(null)
const loading = ref(true)
const acting = ref(false)
const dialogError = ref('')
const dialogKind = ref<OrderAction | null>(null)
const dialogVisible = ref(false)
const directory = ref<DirectoryUser[]>([])

const dueDate = ref('')
const priority = ref('media')
const executedService = ref('')
const hoursWorked = ref<number | null>(null)
const materials = ref('')
const cancelReason = ref('')
const assignee = ref('')

const priorityOptions = [
  { label: 'Baixa', value: 'baixa' },
  { label: 'Média', value: 'media' },
  { label: 'Alta', value: 'alta' },
  { label: 'Crítica', value: 'critica' },
]

const eventLabels: Record<string, string> = {
  created: 'Criação',
  status_changed: 'Mudança de situação',
  assigned: 'Atribuição',
  due_changed: 'Prazo alterado',
  priority_changed: 'Prioridade alterada',
  note: 'Anotação',
}

const isOpen = computed(() =>
  order.value ? ['solicitada', 'aberta', 'em_execucao'].includes(order.value.status) : false,
)

const canApprove = computed(
  () => order.value?.status === 'solicitada' && auth.can('orders.manage'),
)
const canStart = computed(() => {
  if (order.value?.status !== 'aberta' || !auth.can('orders.transition')) return false
  if (auth.role === 'manutencao' && order.value.assignee && order.value.assignee !== auth.user?.id)
    return false
  return true
})
const canClose = computed(() => {
  if (order.value?.status !== 'em_execucao' || !auth.can('orders.close')) return false
  if (auth.role === 'manutencao' && order.value.assignee && order.value.assignee !== auth.user?.id)
    return false
  return true
})
const canCancel = computed(() => isOpen.value && auth.can('orders.cancel'))
const canReopen = computed(() => order.value?.status === 'encerrada' && auth.can('orders.reopen'))
const canAssign = computed(() => {
  if (!isOpen.value) return false
  return auth.can('orders.assign') || auth.role === 'manutencao'
})
const canSelfAssign = computed(() => {
  if (order.value?.status !== 'aberta' || auth.role !== 'manutencao') return false
  return order.value.assignee !== auth.user?.id
})

const dialogTitle = computed(() => {
  const labels: Record<string, string> = {
    approve: 'Aprovar solicitação',
    close: 'Encerrar ordem',
    cancel: 'Cancelar ordem',
    reopen: 'Reabrir ordem',
    assign: 'Definir responsável',
    start: 'Iniciar execução',
  }
  return labels[dialogKind.value ?? ''] ?? ''
})

async function load(): Promise<void> {
  loading.value = true
  try {
    order.value = await getOrder(String(route.params.id))
    if (canAssign.value && auth.can('orders.assign')) {
      directory.value = await fetchDirectory()
    }
  } catch (error) {
    notifications.error('Falha ao carregar ordem', apiErrorMessage(error))
  } finally {
    loading.value = false
  }
}

function openDialog(kind: OrderAction): void {
  dialogKind.value = kind
  dialogVisible.value = true
  dialogError.value = ''
  if (!order.value) return
  if (kind === 'approve') {
    dueDate.value = order.value.due_date ?? ''
    priority.value = order.value.priority
  }
  if (kind === 'reopen') dueDate.value = ''
  if (kind === 'close') {
    executedService.value = ''
    hoursWorked.value = null
    materials.value = ''
  }
  if (kind === 'cancel') cancelReason.value = ''
  if (kind === 'assign') assignee.value = order.value.assignee ?? ''
}

function closeDialog(): void {
  dialogError.value = ''
  dialogVisible.value = false
  dialogKind.value = null
}

async function runAction(payload: Record<string, unknown> = {}): Promise<void> {
  if (!order.value || !dialogKind.value) return
  acting.value = true
  try {
    const action = dialogKind.value
    order.value = await orderAction(order.value.id, action, payload)
    notifications.success('Ordem atualizada', `OM-${order.value.number} atualizada com sucesso.`)
    closeDialog()
  } catch (error) {
    dialogError.value = apiErrorMessage(error)
    notifications.error('Não foi possível atualizar', apiErrorMessage(error))
  } finally {
    acting.value = false
  }
}

async function submitDialog(): Promise<void> {
  if (!order.value || !dialogKind.value) return
  dialogError.value = ''
  if (dialogKind.value === 'approve' && !dueDate.value) {
    dialogError.value = 'Informe o prazo da ordem.'
    return
  }
  if (dialogKind.value === 'close' && !executedService.value.trim()) {
    dialogError.value = 'Descreva o serviço executado.'
    return
  }
  if (dialogKind.value === 'cancel' && !cancelReason.value.trim()) {
    dialogError.value = 'Informe a justificativa do cancelamento.'
    return
  }
  if (dialogKind.value === 'reopen' && !dueDate.value) {
    dialogError.value = 'Informe o novo prazo.'
    return
  }
  if (dialogKind.value === 'approve') {
    await runAction({ due_date: dueDate.value || null, priority: priority.value })
  } else if (dialogKind.value === 'close') {
    await runAction({
      executed_service: executedService.value,
      hours_worked: hoursWorked.value,
      materials: materials.value,
    })
  } else if (dialogKind.value === 'cancel') {
    await runAction({ cancel_reason: cancelReason.value })
  } else if (dialogKind.value === 'reopen') {
    await runAction({ due_date: dueDate.value })
  } else if (dialogKind.value === 'assign') {
    await runAction({ assignee: assignee.value || null })
  } else {
    await runAction({})
  }
}

async function assignToSelf(): Promise<void> {
  if (!order.value || !auth.user) return
  acting.value = true
  try {
    order.value = await orderAction(order.value.id, 'assign', { assignee: auth.user.id })
    notifications.success('Ordem assumida', 'Você é o novo responsável pela ordem.')
  } catch (error) {
    notifications.error('Não foi possível assumir', apiErrorMessage(error))
  } finally {
    acting.value = false
  }
}

function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  return new Date(value.length <= 10 ? `${value}T12:00:00` : value).toLocaleDateString('pt-BR')
}

function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  return new Date(value).toLocaleString('pt-BR')
}

onMounted(load)
</script>

<template>
  <div>
    <div class="page-header">
      <div>
        <div class="flex align-center gap-2 flex-wrap">
          <h2 v-if="order">OM-{{ order.number }}</h2>
          <StatusTag v-if="order" :status="order.status" />
          <DueBadge v-if="order && isOpen" :state="order.due_state" />
        </div>
        <p v-if="order">{{ order.asset_detail?.name }} · {{ order.asset_detail?.code }}</p>
      </div>
      <div class="actions">
        <Button label="Voltar" icon="pi pi-arrow-left" text @click="router.back()" />
        <Button v-if="canSelfAssign" label="Assumir para mim" icon="pi pi-user-plus" :loading="acting" @click="assignToSelf" />
        <Button v-if="canAssign && auth.can('orders.assign')" label="Responsável" icon="pi pi-user-edit" outlined @click="openDialog('assign')" />
        <Button v-if="canApprove" label="Aprovar" icon="pi pi-check" @click="openDialog('approve')" />
        <Button v-if="canStart" label="Iniciar" icon="pi pi-play" @click="openDialog('start')" />
        <Button v-if="canClose" label="Encerrar" icon="pi pi-check-circle" severity="success" @click="openDialog('close')" />
        <Button v-if="canReopen" label="Reabrir" icon="pi pi-replay" @click="openDialog('reopen')" />
        <Button v-if="canCancel" label="Cancelar" icon="pi pi-times" severity="danger" text @click="openDialog('cancel')" />
      </div>
    </div>

    <div v-if="loading" class="card">
      <i class="pi pi-spin pi-spinner"></i> Carregando ordem…
    </div>
    <EmptyState v-else-if="!order" message="Ordem não encontrada." />

    <div v-else class="detail-grid">
      <div>
        <section class="card">
          <div class="card-title">
            <h3>Descrição</h3>
            <span class="badge" :class="order.priority === 'critica' ? 'overdue' : 'neutral'">
              {{ order.priority_display }}
            </span>
          </div>
          <p style="margin-top: 0; white-space: pre-line">{{ order.description }}</p>
          <div v-if="order.executed_service" class="mt-4">
            <strong>Serviço executado</strong>
            <p style="white-space: pre-line">{{ order.executed_service }}</p>
            <div class="flex gap-3 flex-wrap muted">
              <span>Horas: {{ order.hours_worked ?? '—' }}</span>
              <span v-if="order.materials">Materiais: {{ order.materials }}</span>
            </div>
          </div>
          <div v-if="order.cancel_reason" class="alert error mt-4">
            Cancelamento: {{ order.cancel_reason }}
          </div>
        </section>

        <section class="card">
          <div class="card-title">
            <h3>Histórico</h3>
            <span class="hint">Registro imutável</span>
          </div>
          <div v-if="order.events && order.events.length" class="timeline">
            <div v-for="event in order.events" :key="event.id" class="timeline-item">
              <div class="timeline-dot"></div>
              <div class="timeline-body">
                <strong>{{ eventLabels[event.event_type] ?? event.event_type }}</strong>
                <p v-if="event.note">{{ event.note }}</p>
                <small>
                  {{ event.actor_name || 'Sistema' }} · {{ formatDateTime(event.created_at) }}
                  <template v-if="event.from_status && event.to_status">
                    · {{ event.from_status }} → {{ event.to_status }}
                  </template>
                </small>
              </div>
            </div>
          </div>
          <EmptyState v-else message="Sem eventos registrados." />
        </section>
      </div>

      <aside>
        <section class="card">
          <div class="card-title"><h3>Dados da ordem</h3></div>
          <div class="field mt-2">
            <label>Ativo</label>
            <span>{{ order.asset_detail?.name }} ({{ order.asset_detail?.code }})</span>
          </div>
          <div class="field mt-2">
            <label>Hierarquia</label>
            <span class="muted">{{ order.asset_detail?.plant_unit_name }} / {{ order.asset_detail?.line_name }}</span>
          </div>
          <div class="field mt-2">
            <label>Responsável</label>
            <span :class="{ 'text-danger': order.assignee_active === false }">{{ order.assignee_display }}</span>
          </div>
          <div class="field mt-2">
            <label>Prazo</label>
            <span>{{ formatDate(order.due_date) }}</span>
          </div>
          <div class="field mt-2">
            <label>Abertura</label>
            <span>{{ formatDateTime(order.opened_at ?? order.created_at) }}</span>
          </div>
          <div class="field mt-2">
            <label>Início da execução</label>
            <span>{{ formatDateTime(order.started_at) }}</span>
          </div>
          <div class="field mt-2">
            <label>Encerramento</label>
            <span>{{ formatDateTime(order.closed_at) }}</span>
            <span v-if="order.closed_late" class="badge overdue mt-2">Encerrada fora do prazo</span>
          </div>
        </section>
      </aside>
    </div>

    <Dialog v-model:visible="dialogVisible" :header="dialogTitle" modal :style="{ width: '480px' }">
      <div class="dialog-form">
        <template v-if="dialogKind === 'approve'">
          <div class="field">
            <label for="approve-due">Prazo *</label>
            <input id="approve-due" v-model="dueDate" type="date" class="p-inputtext" />
          </div>
          <div class="field">
            <label for="approve-priority">Prioridade</label>
            <Select id="approve-priority" v-model="priority" :options="priorityOptions" option-label="label" option-value="value" />
          </div>
        </template>
        <template v-else-if="dialogKind === 'close'">
          <div class="field">
            <label for="service">Serviço executado *</label>
            <Textarea id="service" v-model="executedService" rows="4" auto-resize />
          </div>
          <div class="filters-grid" style="grid-template-columns: 1fr 1fr">
            <div class="field">
              <label for="hours">Horas trabalhadas</label>
              <InputNumber id="hours" v-model="hoursWorked" :min="0" :max="9999" :max-fraction-digits="2" />
            </div>
            <div class="field">
              <label for="materials">Materiais utilizados</label>
              <input id="materials" v-model="materials" class="p-inputtext" />
            </div>
          </div>
        </template>
        <template v-else-if="dialogKind === 'cancel'">
          <div class="field">
            <label for="cancel-reason">Justificativa *</label>
            <Textarea id="cancel-reason" v-model="cancelReason" rows="4" auto-resize />
          </div>
        </template>
        <template v-else-if="dialogKind === 'reopen'">
          <div class="field">
            <label for="reopen-due">Novo prazo *</label>
            <input id="reopen-due" v-model="dueDate" type="date" class="p-inputtext" />
          </div>
        </template>
        <template v-else-if="dialogKind === 'assign'">
          <div class="field">
            <label for="assignee">Responsável</label>
            <Select
              id="assignee"
              v-model="assignee"
              :options="directory"
              option-label="display_name"
              option-value="id"
              placeholder="Selecione"
              show-clear
            />
          </div>
        </template>
        <p v-else class="muted">Confirma a operação nesta ordem?</p>
        <div v-if="dialogError" class="alert error">{{ dialogError }}</div>
        <div class="flex gap-2">
          <Button label="Confirmar" icon="pi pi-check" :loading="acting" @click="submitDialog" />
          <Button label="Voltar" text @click="closeDialog" />
        </div>
      </div>
    </Dialog>
  </div>
</template>
