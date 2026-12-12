<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import Button from 'primevue/button'
import Checkbox from 'primevue/checkbox'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Password from 'primevue/password'
import Select from 'primevue/select'
import { useConfirm } from 'primevue/useconfirm'

import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import { apiErrorMessage } from '@/api/http'
import {
  createUser,
  deactivateUser,
  listUsers,
  resetPassword,
  updateUser,
} from '@/api/users'
import type { Role, User } from '@/api/types'
import { useNotificationsStore } from '@/stores/notifications'

const notifications = useNotificationsStore()
const confirm = useConfirm()

const users = ref<User[]>([])
const loading = ref(true)
const search = ref('')
const dialogVisible = ref(false)
const editing = ref<User | null>(null)
const saving = ref(false)
const formError = ref('')
const resetVisible = ref(false)
const resetTarget = ref<User | null>(null)
const newPassword = ref('')

const form = reactive({
  email: '',
  first_name: '',
  last_name: '',
  role: 'operador' as Role,
  password: '',
  is_active: true,
  is_service_account: false,
})

const roleOptions = [
  { label: 'Administrador', value: 'admin' },
  { label: 'Manutenção', value: 'manutencao' },
  { label: 'Operador', value: 'operador' },
  { label: 'Analista de manutenção', value: 'analista_manutencao' },
]

const filtered = computed(() => {
  const term = search.value.trim().toLowerCase()
  if (!term) return users.value
  return users.value.filter((user) =>
    `${user.display_name} ${user.email} ${user.role}`.toLowerCase().includes(term),
  )
})

function roleLabel(role: string): string {
  return roleOptions.find((option) => option.value === role)?.label ?? role
}

async function load(): Promise<void> {
  loading.value = true
  try {
    users.value = (await listUsers()).results
  } catch (error) {
    notifications.error('Falha ao carregar usuários', apiErrorMessage(error))
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  editing.value = null
  form.email = ''
  form.first_name = ''
  form.last_name = ''
  form.role = 'operador'
  form.password = ''
  form.is_active = true
  form.is_service_account = false
  formError.value = ''
  dialogVisible.value = true
}

function openEdit(user: User): void {
  editing.value = user
  form.email = user.email
  form.first_name = user.first_name
  form.last_name = user.last_name
  form.role = (user.role || 'operador') as Role
  form.password = ''
  form.is_active = user.is_active
  form.is_service_account = user.is_service_account ?? false
  formError.value = ''
  dialogVisible.value = true
}

async function save(): Promise<void> {
  saving.value = true
  formError.value = ''
  try {
    if (editing.value) {
      await updateUser(editing.value.id, {
        email: form.email,
        first_name: form.first_name,
        last_name: form.last_name,
        role: form.role,
        is_active: form.is_active,
        is_service_account: form.is_service_account,
      })
      notifications.success('Usuário atualizado')
    } else {
      await createUser({
        email: form.email,
        first_name: form.first_name,
        last_name: form.last_name,
        role: form.role,
        password: form.password,
        is_service_account: form.is_service_account,
      })
      notifications.success('Usuário criado')
    }
    dialogVisible.value = false
    await load()
  } catch (error) {
    formError.value = apiErrorMessage(error)
  } finally {
    saving.value = false
  }
}

function deactivate(user: User): void {
  confirm.require({
    message: `Desativar ${user.display_name}? O acesso é negado imediatamente e as ordens abertas ficam sem responsável ativo.`,
    header: 'Desativar usuário',
    icon: 'pi pi-user-minus',
    acceptLabel: 'Desativar',
    rejectLabel: 'Cancelar',
    accept: async () => {
      try {
        await deactivateUser(user.id)
        notifications.success('Usuário desativado')
        await load()
      } catch (error) {
        notifications.error('Não foi possível desativar', apiErrorMessage(error))
      }
    },
  })
}

function openReset(user: User): void {
  resetTarget.value = user
  newPassword.value = ''
  resetVisible.value = true
}

async function submitReset(): Promise<void> {
  if (!resetTarget.value) return
  try {
    await resetPassword(resetTarget.value.id, newPassword.value)
    notifications.success('Senha redefinida', 'As sessões existentes foram invalidadas.')
    resetVisible.value = false
  } catch (error) {
    notifications.error('Não foi possível redefinir', apiErrorMessage(error))
  }
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader
      title="Usuários"
      subtitle="Cadastre pessoas e usuários de serviço, atribua perfis e controle o acesso."
    >
      <template #actions>
        <Button label="Novo usuário" icon="pi pi-user-plus" data-test="new-user" @click="openCreate" />
      </template>
    </PageHeader>

    <section class="card">
      <div class="card-title">
        <h3>{{ filtered.length }} usuário(s)</h3>
        <InputText v-model="search" placeholder="Buscar por nome, e-mail ou perfil" style="max-width: 320px" />
      </div>
      <div class="table-wrap">
        <DataTable :value="filtered" :loading="loading" data-key="id" size="small" responsive-layout="scroll">
          <Column header="Nome">
            <template #body="{ data: row }">
              <strong>{{ row.display_name }}</strong>
              <small class="muted" style="display: block">{{ row.email }}</small>
            </template>
          </Column>
          <Column header="Perfil" style="width: 190px">
            <template #body="{ data: row }">
              <span class="badge neutral">{{ roleLabel(row.role) }}</span>
              <span v-if="row.is_service_account" class="badge info" style="margin-left: 4px">Serviço</span>
            </template>
          </Column>
          <Column header="Situação" style="width: 110px">
            <template #body="{ data: row }">
              <span class="badge" :class="row.is_active ? 'ontime' : 'overdue'">
                {{ row.is_active ? 'Ativo' : 'Inativo' }}
              </span>
            </template>
          </Column>
          <Column header="" style="width: 280px">
            <template #body="{ data: row }">
              <div class="table-actions">
                <Button icon="pi pi-pencil" text size="small" aria-label="Editar" @click="openEdit(row)" />
                <Button icon="pi pi-key" text size="small" aria-label="Redefinir senha" @click="openReset(row)" />
                <Button
                  v-if="row.is_active"
                  icon="pi pi-user-minus"
                  text
                  size="small"
                  severity="danger"
                  aria-label="Desativar"
                  @click="deactivate(row)"
                />
              </div>
            </template>
          </Column>
          <template #empty>
            <EmptyState message="Nenhum usuário encontrado." />
          </template>
        </DataTable>
      </div>
    </section>

    <Dialog
      v-model:visible="dialogVisible"
      :header="editing ? 'Editar usuário' : 'Novo usuário'"
      modal
      :style="{ width: '520px' }"
    >
      <form class="dialog-form" @submit.prevent="save">
        <div class="field">
          <label for="user-email">E-mail *</label>
          <InputText id="user-email" v-model="form.email" type="email" />
        </div>
        <div class="filters-grid" style="grid-template-columns: 1fr 1fr">
          <div class="field">
            <label for="user-first">Nome</label>
            <InputText id="user-first" v-model="form.first_name" />
          </div>
          <div class="field">
            <label for="user-last">Sobrenome</label>
            <InputText id="user-last" v-model="form.last_name" />
          </div>
        </div>
        <div class="field">
          <label for="user-role">Perfil *</label>
          <Select id="user-role" v-model="form.role" :options="roleOptions" option-label="label" option-value="value" />
        </div>
        <div v-if="!editing" class="field">
          <label for="user-password">Senha inicial *</label>
          <Password id="user-password" v-model="form.password" :feedback="true" toggle-mask />
          <small class="muted">Mínimo de 8 caracteres, sem senhas comuns ou só números.</small>
        </div>
        <label class="flex align-center gap-2">
          <Checkbox v-model="form.is_active" binary :disabled="!editing" />
          Usuário ativo
        </label>
        <label class="flex align-center gap-2">
          <Checkbox v-model="form.is_service_account" binary />
          Usuário de serviço dedicado (IA/integrações)
        </label>
        <div v-if="formError" class="alert error">{{ formError }}</div>
        <div class="flex gap-2">
          <Button type="submit" label="Salvar" icon="pi pi-check" :loading="saving" />
          <Button label="Cancelar" text type="button" @click="dialogVisible = false" />
        </div>
      </form>
    </Dialog>

    <Dialog v-model:visible="resetVisible" header="Redefinir senha" modal :style="{ width: '420px' }">
      <div class="dialog-form">
        <p class="muted" style="margin: 0">Nova senha para {{ resetTarget?.display_name }}.</p>
        <div class="field">
          <label for="reset-password">Nova senha *</label>
          <Password id="reset-password" v-model="newPassword" :feedback="true" toggle-mask />
        </div>
        <div class="flex gap-2">
          <Button label="Redefinir" icon="pi pi-key" @click="submitReset" />
          <Button label="Cancelar" text @click="resetVisible = false" />
        </div>
      </div>
    </Dialog>
  </div>
</template>
