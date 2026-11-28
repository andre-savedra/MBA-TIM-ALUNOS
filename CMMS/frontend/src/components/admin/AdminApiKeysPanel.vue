<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import Button from 'primevue/button'
import Checkbox from 'primevue/checkbox'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Select from 'primevue/select'

import { createApiKey, listApiKeys, listScopes, listUsers, revokeApiKey } from '@/api/admin'
import type { ApiKeyCreated } from '@/api/admin'
import { errorMessage } from '@/api/client'
import type { ApiKeyRecord, User } from '@/types/models'

interface ApiKeyForm {
  name: string
  service_user: number | null
  scopes: string[]
  expires_at: string
}

interface ServiceUserOption {
  label: string
  value: number
}

const keys = ref<ApiKeyRecord[]>([])
const scopes = ref<{ value: string; label: string }[]>([])
const users = ref<User[]>([])
const loading = ref(false)
const error = ref('')

const formVisible = ref(false)
const formSaving = ref(false)
const formError = ref('')
const form = ref<ApiKeyForm>({ name: '', service_user: null, scopes: [], expires_at: '' })

const createdKey = ref<ApiKeyCreated | null>(null)
const keyDialogVisible = ref(false)

const serviceUserOptions = computed<ServiceUserOption[]>(() =>
  users.value.map((user) => ({
    label: user.full_name ? `${user.full_name} (${user.email})` : user.email,
    value: user.id,
  })),
)

const statusLabels: Record<ApiKeyRecord['status'], string> = {
  active: 'Ativa',
  revoked: 'Revogada',
  expired: 'Expirada',
}

const statusClasses: Record<ApiKeyRecord['status'], string> = {
  active: 'badge--success',
  revoked: 'badge--danger',
  expired: 'badge--warning',
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const [keysData, scopesData, usersData] = await Promise.all([
      listApiKeys(),
      listScopes(),
      listUsers(),
    ])
    keys.value = keysData.results
    scopes.value = scopesData
    users.value = usersData.results
  } catch (err) {
    error.value = errorMessage(err, 'Não foi possível carregar as chaves de API.')
  } finally {
    loading.value = false
  }
}

async function reloadKeys(): Promise<void> {
  const data = await listApiKeys()
  keys.value = data.results
}

function openCreate(): void {
  form.value = { name: '', service_user: null, scopes: [], expires_at: '' }
  formError.value = ''
  formVisible.value = true
}

async function submitCreate(): Promise<void> {
  formError.value = ''

  const name = form.value.name.trim()
  if (!name) {
    formError.value = 'Informe um nome para a chave.'
    return
  }

  const serviceUser = form.value.service_user
  if (serviceUser === null) {
    formError.value = 'Selecione o usuário de serviço.'
    return
  }

  const selectedScopes = [...form.value.scopes]
  if (selectedScopes.length === 0) {
    formError.value = 'Selecione ao menos um escopo.'
    return
  }

  formSaving.value = true
  try {
    const created = await createApiKey({
      name,
      service_user: serviceUser,
      scopes: selectedScopes,
      expires_at: form.value.expires_at ? form.value.expires_at : null,
    })
    formVisible.value = false
    createdKey.value = created
    keyDialogVisible.value = true
    await reloadKeys()
  } catch (err) {
    formError.value = errorMessage(err, 'Não foi possível criar a chave de API.')
  } finally {
    formSaving.value = false
  }
}

async function revoke(key: ApiKeyRecord): Promise<void> {
  if (!window.confirm(`Revogar a chave "${key.name}"? Esta ação não pode ser desfeita.`)) {
    return
  }

  error.value = ''
  try {
    await revokeApiKey(key.id)
    await reloadKeys()
  } catch (err) {
    error.value = errorMessage(err, 'Não foi possível revogar a chave de API.')
  }
}

function closeKeyDialog(): void {
  keyDialogVisible.value = false
  createdKey.value = null
}

function scopeLabel(value: string): string {
  return scopes.value.find((scope) => scope.value === value)?.label ?? value
}

function formatDate(value: string | null): string {
  if (!value) return '—'
  const [year, month, day] = value.slice(0, 10).split('-')
  if (year && month && day) return `${day}/${month}/${year}`
  return value
}

async function copyKey(): Promise<void> {
  const value = createdKey.value?.key
  if (!value) return

  try {
    await navigator.clipboard.writeText(value)
  } catch {
    // Fallback silencioso: alguns navegadores bloqueiam o acesso à área de transferência.
  }
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="card">
    <div class="card__title">
      <h2>Chaves de API</h2>
      <div class="actions">
        <Button
          label="Atualizar"
          icon="pi pi-refresh"
          text
          severity="secondary"
          size="small"
          :loading="loading"
          @click="load"
        />
        <Button label="Nova chave" icon="pi pi-plus" size="small" @click="openCreate" />
      </div>
    </div>

    <Message v-if="error" severity="error" :closable="false" style="margin-bottom: 0.85rem">
      {{ error }}
    </Message>

    <div v-if="loading" class="empty-state">Carregando chaves de API…</div>
    <div v-else-if="keys.length === 0" class="empty-state">Nenhuma chave de API cadastrada.</div>
    <div v-else class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th>Nome</th>
            <th>Prefixo</th>
            <th>Usuário de serviço</th>
            <th>Escopos</th>
            <th>Situação</th>
            <th>Expira em</th>
            <th>Último uso</th>
            <th>Ações</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="key in keys" :key="key.id">
            <td>{{ key.name }}</td>
            <td><code>{{ key.prefix }}</code></td>
            <td>{{ key.service_user_email || '—' }}</td>
            <td>
              <div class="row" style="gap: 0.3rem">
                <span v-for="scope in key.scopes" :key="scope" class="badge badge--info">
                  {{ scopeLabel(scope) }}
                </span>
                <span v-if="key.scopes.length === 0" class="muted small">—</span>
              </div>
            </td>
            <td>
              <span class="badge" :class="statusClasses[key.status]">
                {{ statusLabels[key.status] }}
              </span>
            </td>
            <td>{{ formatDate(key.expires_at) }}</td>
            <td>{{ formatDate(key.last_used_at) }}</td>
            <td>
              <Button
                v-if="key.status === 'active'"
                label="Revogar"
                icon="pi pi-ban"
                text
                size="small"
                severity="danger"
                @click="revoke(key)"
              />
              <span v-else class="muted small">—</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <Dialog
      v-model:visible="formVisible"
      header="Nova chave de API"
      modal
      append-to="self"
      :style="{ width: '560px' }"
    >
      <Message v-if="formError" severity="error" :closable="false" style="margin-bottom: 0.85rem">
        {{ formError }}
      </Message>

      <form class="stack" @submit.prevent="submitCreate">
        <div class="field">
          <label for="api-key-name">Nome</label>
          <InputText id="api-key-name" v-model="form.name" autocomplete="off" placeholder="Ex.: Integração ERP" />
        </div>

        <div class="field">
          <label for="api-key-service-user">Usuário de serviço</label>
          <Select
            input-id="api-key-service-user"
            v-model="form.service_user"
            :options="serviceUserOptions"
            option-label="label"
            option-value="value"
            placeholder="Selecione um usuário"
            style="width: 100%"
          />
        </div>

        <div class="field">
          <label>Escopos</label>
          <div class="row" style="gap: 0.85rem">
            <div v-for="(scope, index) in scopes" :key="scope.value" class="row" style="gap: 0.35rem">
              <Checkbox v-model="form.scopes" :value="scope.value" :input-id="`api-scope-${index}`" />
              <label
                :for="`api-scope-${index}`"
                class="small"
                style="text-transform: none; letter-spacing: 0; font-weight: 500"
              >
                {{ scope.label }}
              </label>
            </div>
          </div>
        </div>

        <div class="field">
          <label for="api-key-expires">Expira em (opcional)</label>
          <InputText id="api-key-expires" v-model="form.expires_at" type="date" />
        </div>

        <div class="actions">
          <Button type="submit" label="Criar chave" icon="pi pi-check" :loading="formSaving" />
          <Button
            type="button"
            label="Cancelar"
            severity="secondary"
            text
            @click="formVisible = false"
          />
        </div>
      </form>
    </Dialog>

    <Dialog
      v-model:visible="keyDialogVisible"
      header="Chave de API criada"
      modal
      append-to="self"
      :closable="false"
      :style="{ width: '580px' }"
    >
      <template v-if="createdKey">
        <Message severity="warn" :closable="false">{{ createdKey.warning }}</Message>

        <p class="small muted" style="margin: 0.85rem 0 0.5rem">
          Copie e guarde a chave agora. Ela não será exibida novamente.
        </p>

        <code class="api-key-value">{{ createdKey.key }}</code>

        <div class="actions" style="margin-top: 1rem">
          <Button label="Copiar" icon="pi pi-copy" @click="copyKey" />
          <Button label="Fechar" severity="secondary" text @click="closeKeyDialog" />
        </div>
      </template>
    </Dialog>
  </div>
</template>

<style scoped>
.api-key-value {
  display: block;
  padding: 0.7rem 0.8rem;
  background: #f8fafc;
  border: 1px solid var(--border);
  border-radius: 10px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.82rem;
  word-break: break-all;
}
</style>
