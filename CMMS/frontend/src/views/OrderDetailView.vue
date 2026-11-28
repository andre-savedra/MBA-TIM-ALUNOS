<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Select from 'primevue/select'
import Textarea from 'primevue/textarea'
import { useToast } from 'primevue/usetoast'

import { errorMessage } from '@/api/client'
import { listAssignableUsers, type AssignableUser } from '@/api/admin'
import {
  approveOrder,
  assignOrder,
  cancelOrder,
  claimOrder,
  closeOrder,
  getOrder,
  reopenOrder,
  startOrder,
} from '@/api/orders'
import DeadlineBadge from '@/components/DeadlineBadge.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { useAuthStore } from '@/stores/auth'
import type { OrderDetail } from '@/types/models'

const props = defineProps<{ id: string }>()

const router = useRouter()
const toast = useToast()
const auth = useAuthStore()

const order = ref<OrderDetail | null>(null)
const loading = ref(false)
const saving = ref(false)
const actionError = ref('')
const assignable = ref<AssignableUser[]>([])
const action = ref<'approve' | 'assign' | 'close' | 'cancel' | 'reopen' | null>(null)

function defaultDue(days = 7): string {
  const date = new Date()
  date.setDate(date.getDate() + days)
  return date.toISOString().slice(0, 10)
}

const form = reactive({
  approveDue: defaultDue(),
  approvePriority: 'media',
  closeService: '',
  closeHours: '',
  closeMaterials: '',
  cancelReason: '',
  assignee: null as number | null,
  reopenDue: defaultDue(),
})

const isAssignee = computed(() => order.value?.assignee === auth.user?.id)
const isAnalyst = computed(() => auth.can('orders.assign'))
const canClaim = computed(
  () => order.value?.status === 'aberta' && !order.value.assignee && auth.user?.role === 'manutencao',
)
const canStart = computed(
  () =>
    order.value?.status === 'aberta' &&
    auth.can('orders.progress') &&
    (isAssignee.value || isAnalyst.value),
)
const canClose = computed(
  () =>
    !!order.value &&
    ['aberta', 'em_execucao'].includes(order.value.status) &&
    (isAssignee.value || auth.can('orders.close')),
)

function formatDate(value: string | null): string {
  if (!value) return '—'
  if (value.length > 10) {
    const date = new Date(value)
    return date.toLocaleString('pt-BR')
  }
  const [year, month, day] = value.split('-')
  return `${day}/${month}/${year}`
}

async function load() {
  loading.value = true
  try {
    order.value = await getOrder(props.id)
    form.approvePriority = order.value.priority
    form.approveDue = order.value.due_date ?? defaultDue()
  } catch (error) {
    toast.add({ severity: 'error', summary: 'Erro', detail: errorMessage(error), life: 4000 })
  } finally {
    loading.value = false
  }
}

async function openAction(next: typeof action.value) {
  actionError.value = ''
  action.value = next
  if (next === 'assign' && assignable.value.length === 0) {
    try {
      assignable.value = await listAssignableUsers()
    } catch (error) {
      actionError.value = errorMessage(error)
    }
  }
}

async function runSimple(kind: 'claim' | 'start') {
  saving.value = true
  actionError.value = ''
  try {
    if (kind === 'claim') {
      order.value = await claimOrder(Number(props.id))
    } else {
      order.value = await startOrder(Number(props.id))
    }
    toast.add({ severity: 'success', summary: 'Ordem atualizada', life: 2500 })
  } catch (error) {
    actionError.value = errorMessage(error)
  } finally {
    saving.value = false
  }
}

async function confirmAction() {
  if (!order.value) return
  saving.value = true
  actionError.value = ''
  try {
    if (action.value === 'approve') {
      order.value = await approveOrder(order.value.id, {
        due_date: form.approveDue,
        priority: form.approvePriority,
      })
    } else if (action.value === 'assign') {
      order.value = await assignOrder(order.value.id, form.assignee)
    } else if (action.value === 'close') {
      order.value = await closeOrder(order.value.id, {
        executed_service: form.closeService,
        hours_worked: form.closeHours ? Number(form.closeHours) : null,
        materials: form.closeMaterials,
      })
    } else if (action.value === 'cancel') {
      order.value = await cancelOrder(order.value.id, form.cancelReason)
    } else if (action.value === 'reopen') {
      order.value = await reopenOrder(order.value.id, form.reopenDue)
    }
    action.value = null
    toast.add({ severity: 'success', summary: 'Ordem atualizada', life: 2500 })
  } catch (error) {
    actionError.value = errorMessage(error)
  } finally {
    saving.value = false
  }
}

function cancelAction() {
  action.value = null
  actionError.value = ''
}

onMounted(load)
</script>

<template>
  <div class="stack">
    <div class="page-header">
      <div>
        <div class="row">
          <h1 v-if="order">{{ order.number }} · {{ order.title }}</h1>
          <h1 v-else>Ordem de manutenção</h1>
          <StatusBadge v-if="order" :status="order.status" />
          <DeadlineBadge v-if="order" :state="order.deadline_state" />
        </div>
        <p v-if="order">{{ order.asset_name }} ({{ order.asset_code }}) · {{ order.line_name }}</p>
      </div>
      <Button label="Voltar" icon="pi pi-arrow-left" text severity="secondary" @click="router.back()" />
    </div>

    <Message v-if="actionError" severity="error" :closable="false">{{ actionError }}</Message>

    <div v-if="loading" class="card muted">Carregando ordem…</div>

    <div v-else-if="order" class="grid grid--2">
      <div class="stack">
        <section class="card">
          <div class="card__title"><h2>Descrição</h2></div>
          <p style="white-space: pre-line">{{ order.description }}</p>

          <template v-if="order.executed_service">
            <div class="card__title" style="margin-top: 1rem"><h2>Serviço executado</h2></div>
            <p style="white-space: pre-line">{{ order.executed_service }}</p>
            <div class="row small muted">
              <span>Horas: {{ order.hours_worked ?? '—' }}</span>
              <span>Materiais: {{ order.materials || '—' }}</span>
            </div>
          </template>

          <template v-if="order.cancellation_reason">
            <div class="card__title" style="margin-top: 1rem"><h2>Motivo do cancelamento</h2></div>
            <p>{{ order.cancellation_reason }}</p>
          </template>
        </section>

        <section class="card">
          <div class="card__title"><h2>Ações</h2></div>
          <div class="actions">
            <Button
              v-if="order.status === 'solicitada' && isAnalyst"
              label="Aprovar e abrir"
              icon="pi pi-check-circle"
              @click="openAction('approve')"
            />
            <Button
              v-if="canClaim"
              label="Assumir ordem"
              icon="pi pi-user-plus"
              severity="secondary"
              :loading="saving"
              @click="runSimple('claim')"
            />
            <Button
              v-if="canStart"
              label="Iniciar execução"
              icon="pi pi-play"
              :loading="saving"
              @click="runSimple('start')"
            />
            <Button
              v-if="canClose"
              label="Encerrar ordem"
              icon="pi pi-check"
              severity="success"
              @click="openAction('close')"
            />
            <Button
              v-if="isAnalyst && order.status !== 'encerrada' && order.status !== 'cancelada'"
              label="Atribuir responsável"
              icon="pi pi-users"
              severity="secondary"
              @click="openAction('assign')"
            />
            <Button
              v-if="isAnalyst && order.status !== 'encerrada' && order.status !== 'cancelada'"
              label="Cancelar ordem"
              icon="pi pi-times"
              severity="danger"
              outlined
              @click="openAction('cancel')"
            />
            <Button
              v-if="isAnalyst && order.status === 'encerrada'"
              label="Reabrir ordem"
              icon="pi pi-replay"
              severity="warning"
              @click="openAction('reopen')"
            />
            <span
              v-if="!canClaim && !canStart && !canClose && !isAnalyst"
              class="small muted"
            >
              Seu perfil não possui ações disponíveis para esta ordem.
            </span>
          </div>

          <div v-if="action" class="stack" style="margin-top: 1rem">
            <div v-if="action === 'approve'" class="grid grid--2">
              <div class="field">
                <label for="approve-due">Prazo</label>
                <InputText id="approve-due" v-model="form.approveDue" type="date" />
              </div>
              <div class="field">
                <label for="approve-priority">Prioridade</label>
                <Select
                  input-id="approve-priority"
                  v-model="form.approvePriority"
                  :options="[
                    { label: 'Baixa', value: 'baixa' },
                    { label: 'Média', value: 'media' },
                    { label: 'Alta', value: 'alta' },
                    { label: 'Crítica', value: 'critica' },
                  ]"
                  option-label="label"
                  option-value="value"
                />
              </div>
            </div>

            <div v-if="action === 'close'" class="stack">
              <div class="field">
                <label for="close-service">Serviço executado</label>
                <Textarea id="close-service" v-model="form.closeService" rows="3" auto-resize />
              </div>
              <div class="grid grid--2">
                <div class="field">
                  <label for="close-hours">Horas trabalhadas</label>
                  <InputText id="close-hours" v-model="form.closeHours" type="number" step="0.5" />
                </div>
                <div class="field">
                  <label for="close-materials">Materiais utilizados</label>
                  <InputText id="close-materials" v-model="form.closeMaterials" />
                </div>
              </div>
            </div>

            <div v-if="action === 'cancel'" class="field">
              <label for="cancel-reason">Motivo do cancelamento</label>
              <Textarea id="cancel-reason" v-model="form.cancelReason" rows="2" auto-resize />
            </div>

            <div v-if="action === 'reopen'" class="field">
              <label for="reopen-due">Novo prazo</label>
              <InputText id="reopen-due" v-model="form.reopenDue" type="date" />
            </div>

            <div v-if="action === 'assign'" class="field">
              <label for="assignee">Responsável</label>
              <Select
                input-id="assignee"
                v-model="form.assignee"
                :options="assignable"
                option-label="full_name"
                option-value="id"
                placeholder="Selecione um usuário de manutenção"
                show-clear
              />
            </div>

            <div class="actions">
              <Button label="Confirmar" icon="pi pi-check" :loading="saving" @click="confirmAction" />
              <Button label="Cancelar" text severity="secondary" @click="cancelAction" />
            </div>
          </div>
        </section>
      </div>

      <div class="stack">
        <section class="card">
          <div class="card__title"><h2>Dados da ordem</h2></div>
          <dl class="stack small" style="margin: 0">
            <div>
              <strong>Ativo:</strong>
              <RouterLink :to="{ name: 'asset-detail', params: { id: order.asset } }">
                {{ order.asset_name }} ({{ order.asset_code }})
              </RouterLink>
            </div>
            <div><strong>Unidade:</strong> {{ order.plant_unit_name }}</div>
            <div><strong>Departamento:</strong> {{ order.department_name }}</div>
            <div><strong>Linha:</strong> {{ order.line_name }}</div>
            <div><strong>Prioridade:</strong> {{ order.priority_display }}</div>
            <div><strong>Responsável:</strong> {{ order.assignee_name ?? 'Sem responsável' }}</div>
            <div><strong>Solicitante:</strong> {{ order.requested_by_name ?? '—' }}</div>
            <div><strong>Prazo:</strong> {{ formatDate(order.due_date) }}</div>
            <div><strong>Aberta em:</strong> {{ formatDate(order.opened_at) }}</div>
            <div><strong>Encerrada em:</strong> {{ formatDate(order.closed_at) }}</div>
            <div v-if="order.closed_late"><strong>Encerrada fora do prazo:</strong> sim</div>
          </dl>
        </section>

        <section class="card">
          <div class="card__title"><h2>Histórico</h2></div>
          <div v-if="order.events.length === 0" class="empty-state">Nenhum evento registrado.</div>
          <ul v-else class="timeline">
            <li v-for="event in order.events" :key="event.id" class="timeline__item">
              <div class="row">
                <strong class="small">{{ event.message || event.event_type }}</strong>
              </div>
              <div class="small muted">
                {{ event.actor_name ?? 'Sistema' }} · {{ formatDate(event.created_at) }}
              </div>
            </li>
          </ul>
        </section>
      </div>
    </div>
  </div>
</template>
