<script setup lang="ts">
import { onMounted, ref } from 'vue'
import Button from 'primevue/button'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Password from 'primevue/password'
import Select from 'primevue/select'

import { activateUser, createUser, deactivateUser, listUsers, setUserPassword } from '@/api/admin'
import { errorMessage } from '@/api/client'
import type { Role, User } from '@/types/models'

const roleLabels: Record<Role, string> = {
  admin: 'Administrador',
  manutencao: 'Manutenção',
  operador: 'Operador',
  analista_manutencao: 'Analista de manutenção',
}

const roleOptions: { label: string; value: Role }[] = [
  { label: roleLabels.admin, value: 'admin' },
  { label: roleLabels.manutencao, value: 'manutencao' },
  { label: roleLabels.operador, value: 'operador' },
  { label: roleLabels.analista_manutencao, value: 'analista_manutencao' },
]

interface CreateUserForm {
  email: string
  first_name: string
  last_name: string
  role: Role
  password: string
}

const users = ref<User[]>([])
const loading = ref(false)
const error = ref('')
const feedback = ref('')

const createVisible = ref(false)
const createSaving = ref(false)
const createError = ref('')
const createForm = ref<CreateUserForm>({
  email: '',
  first_name: '',
  last_name: '',
  role: 'operador',
  password: '',
})

const passwordVisible = ref(false)
const passwordSaving = ref(false)
const passwordError = ref('')
const passwordUser = ref<User | null>(null)
const newPassword = ref('')

async function loadUsers(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const data = await listUsers()
    users.value = data.results
  } catch (err) {
    error.value = errorMessage(err, 'Não foi possível carregar os usuários.')
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  createForm.value = { email: '', first_name: '', last_name: '', role: 'operador', password: '' }
  createError.value = ''
  createVisible.value = true
}

async function submitCreate(): Promise<void> {
  createError.value = ''
  feedback.value = ''

  if (!createForm.value.email.trim()) {
    createError.value = 'Informe o e-mail do usuário.'
    return
  }
  if (!createForm.value.password) {
    createError.value = 'Informe uma senha inicial.'
    return
  }

  createSaving.value = true
  try {
    await createUser({
      email: createForm.value.email.trim(),
      first_name: createForm.value.first_name.trim(),
      last_name: createForm.value.last_name.trim(),
      role: createForm.value.role,
      password: createForm.value.password,
    })
    createVisible.value = false
    feedback.value = 'Usuário criado com sucesso.'
    await loadUsers()
  } catch (err) {
    createError.value = errorMessage(err, 'Não foi possível criar o usuário.')
  } finally {
    createSaving.value = false
  }
}

function openPassword(user: User): void {
  passwordUser.value = user
  newPassword.value = ''
  passwordError.value = ''
  passwordVisible.value = true
}

async function submitPassword(): Promise<void> {
  const user = passwordUser.value
  if (!user) return

  passwordError.value = ''
  if (!newPassword.value) {
    passwordError.value = 'Informe a nova senha.'
    return
  }

  passwordSaving.value = true
  try {
    await setUserPassword(user.id, newPassword.value)
    passwordVisible.value = false
    feedback.value = `Senha de ${user.email} redefinida.`
  } catch (err) {
    passwordError.value = errorMessage(err, 'Não foi possível redefinir a senha.')
  } finally {
    passwordSaving.value = false
  }
}

async function deactivate(user: User): Promise<void> {
  if (!window.confirm(`Desativar o usuário ${user.email}? Ele perderá o acesso ao sistema.`)) {
    return
  }

  error.value = ''
  feedback.value = ''
  try {
    await deactivateUser(user.id)
    feedback.value = 'Usuário desativado.'
    await loadUsers()
  } catch (err) {
    error.value = errorMessage(err, 'Não foi possível desativar o usuário.')
  }
}

async function activate(user: User): Promise<void> {
  error.value = ''
  feedback.value = ''
  try {
    await activateUser(user.id)
    feedback.value = 'Usuário ativado.'
    await loadUsers()
  } catch (err) {
    error.value = errorMessage(err, 'Não foi possível ativar o usuário.')
  }
}

onMounted(() => {
  void loadUsers()
})
</script>

<template>
  <div class="card">
    <div class="card__title">
      <h2>Usuários</h2>
      <div class="actions">
        <Button
          label="Atualizar"
          icon="pi pi-refresh"
          text
          severity="secondary"
          size="small"
          :loading="loading"
          @click="loadUsers"
        />
        <Button label="Novo usuário" icon="pi pi-plus" size="small" @click="openCreate" />
      </div>
    </div>

    <Message v-if="error" severity="error" :closable="false" style="margin-bottom: 0.85rem">
      {{ error }}
    </Message>
    <Message v-if="feedback" severity="success" :closable="false" style="margin-bottom: 0.85rem">
      {{ feedback }}
    </Message>

    <div v-if="loading" class="empty-state">Carregando usuários…</div>
    <div v-else-if="users.length === 0" class="empty-state">Nenhum usuário cadastrado.</div>
    <div v-else class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th>Nome</th>
            <th>E-mail</th>
            <th>Perfil</th>
            <th>Situação</th>
            <th>Ações</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="user in users" :key="user.id">
            <td>{{ user.full_name || '—' }}</td>
            <td>{{ user.email }}</td>
            <td>{{ roleLabels[user.role] }}</td>
            <td>
              <span class="badge" :class="user.is_active ? 'badge--success' : 'badge--danger'">
                {{ user.is_active ? 'Ativo' : 'Inativo' }}
              </span>
            </td>
            <td>
              <div class="actions">
                <Button
                  label="Redefinir senha"
                  icon="pi pi-key"
                  text
                  size="small"
                  severity="secondary"
                  @click="openPassword(user)"
                />
                <Button
                  v-if="user.is_active"
                  label="Desativar"
                  icon="pi pi-user-minus"
                  text
                  size="small"
                  severity="danger"
                  @click="deactivate(user)"
                />
                <Button
                  v-else
                  label="Ativar"
                  icon="pi pi-user-plus"
                  text
                  size="small"
                  severity="success"
                  @click="activate(user)"
                />
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <Dialog
      v-model:visible="createVisible"
      header="Novo usuário"
      modal
      append-to="self"
      :style="{ width: '520px' }"
    >
      <Message v-if="createError" severity="error" :closable="false" style="margin-bottom: 0.85rem">
        {{ createError }}
      </Message>

      <form class="stack" @submit.prevent="submitCreate">
        <div class="grid grid--2">
          <div class="field">
            <label for="new-user-first-name">Nome</label>
            <InputText id="new-user-first-name" v-model="createForm.first_name" autocomplete="off" />
          </div>
          <div class="field">
            <label for="new-user-last-name">Sobrenome</label>
            <InputText id="new-user-last-name" v-model="createForm.last_name" autocomplete="off" />
          </div>
        </div>

        <div class="field">
          <label for="new-user-email">E-mail</label>
          <InputText id="new-user-email" v-model="createForm.email" type="email" autocomplete="off" />
        </div>

        <div class="field">
          <label for="new-user-role">Perfil</label>
          <Select
            input-id="new-user-role"
            v-model="createForm.role"
            :options="roleOptions"
            option-label="label"
            option-value="value"
            style="width: 100%"
          />
        </div>

        <div class="field">
          <label for="new-user-password">Senha inicial</label>
          <Password
            v-model="createForm.password"
            :feedback="false"
            toggle-mask
            input-id="new-user-password"
            style="width: 100%"
            :input-style="{ width: '100%' }"
          />
        </div>

        <div class="actions">
          <Button type="submit" label="Salvar" icon="pi pi-check" :loading="createSaving" />
          <Button
            type="button"
            label="Cancelar"
            severity="secondary"
            text
            @click="createVisible = false"
          />
        </div>
      </form>
    </Dialog>

    <Dialog
      v-model:visible="passwordVisible"
      header="Redefinir senha"
      modal
      append-to="self"
      :style="{ width: '440px' }"
    >
      <p v-if="passwordUser" class="small muted">
        Usuário: <strong>{{ passwordUser.email }}</strong>
      </p>

      <Message v-if="passwordError" severity="error" :closable="false" style="margin-bottom: 0.85rem">
        {{ passwordError }}
      </Message>

      <form class="stack" @submit.prevent="submitPassword">
        <div class="field">
          <label for="reset-password">Nova senha</label>
          <Password
            v-model="newPassword"
            :feedback="false"
            toggle-mask
            input-id="reset-password"
            style="width: 100%"
            :input-style="{ width: '100%' }"
          />
        </div>

        <div class="actions">
          <Button type="submit" label="Redefinir" icon="pi pi-check" :loading="passwordSaving" />
          <Button
            type="button"
            label="Cancelar"
            severity="secondary"
            text
            @click="passwordVisible = false"
          />
        </div>
      </form>
    </Dialog>
  </div>
</template>
