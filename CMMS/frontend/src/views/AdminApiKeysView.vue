<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import Button from 'primevue/button'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import MultiSelect from 'primevue/multiselect'
import Select from 'primevue/select'
import { useConfirm } from 'primevue/useconfirm'

import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import { apiErrorMessage } from '@/api/http'
import { createApiKey, listApiKeys, listScopes, revokeApiKey } from '@/api/apiKeys'
import { listUsers } from '@/api/users'
import type { ApiKey, ApiScope, User } from '@/api/types'
import { useNotificationsStore } from '@/stores/notifications'

const notifications = useNotificationsStore()
const confirm = useConfirm()

const keys = ref<ApiKey[]>([])
const scopes = ref<ApiScope[]>([])
const users = ref<User[]>([])
const loading = ref(true)
const dialogVisible = ref(false)
const saving = ref(false)
const formError = ref('')
const rawKey = ref('')
const rawVisible = ref(false)
const createdName = ref('')

const form = reactive({
  name: '',
  service_user: '',
  scopes: [] as string[],
  expires_at: '',
})

function formatDate(value: string | null): string {
  if (!value) return '—'
  return new Date(value).toLocaleString('pt-BR')
}

function statusLabel(key: ApiKey): { label: string; css: string } {
  if (key.revoked) return { label: 'Revogada', css: 'overdue' }
  if (key.expired) return { label: 'Expirada', css: 'soon' }
  return { label: 'Ativa', css: 'ontime' }
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const [keyPage, scopeList, userPage] = await Promise.all([
      listApiKeys(),
      listScopes(),
      listUsers(),
    ])
    keys.value = keyPage.results
    scopes.value = scopeList
    users.value = userPage.results.filter((user) => user.is_active)
  } catch (error) {
    notifications.error('Falha ao carregar chaves', apiErrorMessage(error))
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  form.name = ''
  form.service_user = ''
  form.scopes = []
  form.expires_at = ''
  formError.value = ''
  dialogVisible.value = true
}

async function save(): Promise<void> {
  saving.value = true
  formError.value = ''
  try {
    const created = await createApiKey({
      name: form.name,
      service_user: form.service_user,
      scopes: form.scopes,
      expires_at: form.expires_at ? `${form.expires_at}T23:59:59-03:00` : null,
    })
    rawKey.value = created.key ?? ''
    createdName.value = created.name
    dialogVisible.value = false
    rawVisible.value = true
    await load()
  } catch (error) {
    formError.value = apiErrorMessage(error)
  } finally {
    saving.value = false
  }
}

async function copyKey(): Promise<void> {
  try {
    await navigator.clipboard.writeText(rawKey.value)
    notifications.success('Chave copiada', 'Guarde-a em local seguro.')
  } catch {
    notifications.warning('Copie manualmente', 'O navegador não permitiu acessar a área de transferência.')
  }
}

function revoke(key: ApiKey): void {
  confirm.require({
    message: `Revogar a chave "${key.name}"? A próxima requisição com ela será recusada imediatamente.`,
    header: 'Revogar chave de API',
    icon: 'pi pi-key',
    acceptLabel: 'Revogar',
    rejectLabel: 'Cancelar',
    accept: async () => {
      try {
        await revokeApiKey(key.id)
        notifications.success('Chave revogada')
        await load()
      } catch (error) {
        notifications.error('Não foi possível revogar', apiErrorMessage(error))
      }
    },
  })
}

function closeRaw(): void {
  rawVisible.value = false
  rawKey.value = ''
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader
      title="Chaves de API"
      subtitle="Credenciais para sistemas terceiros com escopo e expiração controlados."
    >
      <template #actions>
        <Button label="Nova chave" icon="pi pi-plus" data-test="new-key" @click="openCreate" />
      </template>
    </PageHeader>

    <div class="alert info">
      O valor completo da chave aparece apenas uma vez, no momento da criação. O servidor guarda
      somente o hash — se perder, crie outra e revogue a anterior.
    </div>

    <section class="card mt-4">
      <div class="table-wrap">
        <DataTable :value="keys" :loading="loading" data-key="id" size="small" responsive-layout="scroll">
          <Column header="Nome">
            <template #body="{ data: row }">
              <strong>{{ row.name }}</strong>
              <small class="muted" style="display: block">{{ row.service_user_email }}</small>
            </template>
          </Column>
          <Column header="Chave" style="width: 180px">
            <template #body="{ data: row }"><code>{{ row.masked_key }}</code></template>
          </Column>
          <Column header="Escopos">
            <template #body="{ data: row }">
              <div class="flex gap-2 flex-wrap">
                <span v-for="scope in row.scopes" :key="scope" class="badge neutral">{{ scope }}</span>
              </div>
            </template>
          </Column>
          <Column header="Expira" style="width: 170px">
            <template #body="{ data: row }">{{ formatDate(row.expires_at) }}</template>
          </Column>
          <Column header="Último uso" style="width: 170px">
            <template #body="{ data: row }">{{ formatDate(row.last_used_at) }}</template>
          </Column>
          <Column header="Situação" style="width: 110px">
            <template #body="{ data: row }">
              <span class="badge" :class="statusLabel(row).css">{{ statusLabel(row).label }}</span>
            </template>
          </Column>
          <Column header="" style="width: 100px">
            <template #body="{ data: row }">
              <Button
                v-if="!row.revoked"
                icon="pi pi-ban"
                text
                size="small"
                severity="danger"
                aria-label="Revogar"
                @click="revoke(row)"
              />
            </template>
          </Column>
          <template #empty>
            <EmptyState message="Nenhuma chave de API criada." icon="pi pi-key" />
          </template>
        </DataTable>
      </div>
    </section>

    <Dialog v-model:visible="dialogVisible" header="Nova chave de API" modal :style="{ width: '560px' }">
      <form class="dialog-form" @submit.prevent="save">
        <div class="field">
          <label for="key-name">Nome *</label>
          <InputText id="key-name" v-model="form.name" placeholder="Ex.: Integração ERP" />
        </div>
        <div class="field">
          <label for="key-user">Usuário de serviço *</label>
          <Select
            id="key-user"
            v-model="form.service_user"
            :options="users"
            option-label="display_name"
            option-value="id"
            placeholder="Selecione"
            filter
          />
        </div>
        <div class="field">
          <label for="key-scopes">Escopos *</label>
          <MultiSelect
            id="key-scopes"
            v-model="form.scopes"
            :options="scopes"
            option-label="label"
            option-value="value"
            placeholder="Selecione os escopos"
            display="chip"
          />
        </div>
        <div class="field">
          <label for="key-expires">Expiração</label>
          <input id="key-expires" v-model="form.expires_at" type="date" class="p-inputtext" />
        </div>
        <div v-if="formError" class="alert error">{{ formError }}</div>
        <div class="flex gap-2">
          <Button type="submit" label="Emitir chave" icon="pi pi-key" :loading="saving" />
          <Button label="Cancelar" text type="button" @click="dialogVisible = false" />
        </div>
      </form>
    </Dialog>

    <Dialog v-model:visible="rawVisible" header="Guarde a chave agora" modal :style="{ width: '560px' }">
      <div class="dialog-form">
        <div class="alert warning">
          O valor de <strong>{{ createdName }}</strong> não será exibido novamente. Copie e armazene
          com segurança.
        </div>
        <div class="code-value" data-test="raw-key">{{ rawKey }}</div>
        <div class="flex gap-2">
          <Button label="Copiar" icon="pi pi-copy" @click="copyKey" />
          <Button label="Já guardei" text @click="closeRaw" />
        </div>
      </div>
    </Dialog>
  </div>
</template>
