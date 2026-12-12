<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import Button from 'primevue/button'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import Select from 'primevue/select'
import ToggleSwitch from 'primevue/toggleswitch'

import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import { apiErrorMessage } from '@/api/http'
import {
  getMcpSettings,
  listMcpAudit,
  updateMcpSettings,
} from '@/api/integrations'
import type { McpAudit, McpSettings } from '@/api/types'
import { useNotificationsStore } from '@/stores/notifications'

const notifications = useNotificationsStore()

const settings = ref<McpSettings | null>(null)
const audits = ref<McpAudit[]>([])
const loading = ref(true)
const saving = ref(false)
const auditLoading = ref(false)
const error = ref('')

const form = reactive({
  enabled: false,
  write_enabled: false,
  service_user: '' as string | null,
})

const auditFilters = reactive({ tool: '', result: '' })

const toolOptions = [
  { label: 'list_assets', value: 'list_assets' },
  { label: 'list_orders', value: 'list_orders' },
  { label: 'get_dashboard_summary', value: 'get_dashboard_summary' },
  { label: 'create_request', value: 'create_request' },
  { label: 'update_order_status', value: 'update_order_status' },
]

const resultOptions = [
  { label: 'Sucesso', value: 'success' },
  { label: 'Negado', value: 'denied' },
  { label: 'Erro', value: 'error' },
]

const serviceUsers = computed(
  () =>
    settings.value?.available_service_users.filter((user) => user.is_service_account) ?? [],
)

const endpoint = computed(() =>
  typeof window !== 'undefined' ? `${window.location.origin}/mcp` : '/mcp',
)

const canEnable = computed(() => Boolean(form.service_user))

function resultBadge(result: string): string {
  if (result === 'success') return 'ontime'
  if (result === 'denied') return 'soon'
  return 'overdue'
}

function formatDateTime(value: string): string {
  return new Date(value).toLocaleString('pt-BR')
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    settings.value = await getMcpSettings()
    form.enabled = settings.value.enabled
    form.write_enabled = settings.value.write_enabled
    form.service_user = settings.value.service_user
    if (!form.service_user) {
      const first = serviceUsers.value[0]
      if (first) form.service_user = first.id
    }
  } catch (err) {
    error.value = apiErrorMessage(err)
  } finally {
    loading.value = false
  }
}

async function save(): Promise<void> {
  saving.value = true
  error.value = ''
  try {
    settings.value = await updateMcpSettings({
      enabled: form.enabled,
      write_enabled: form.write_enabled,
      service_user: form.service_user || null,
    })
    form.enabled = settings.value.enabled
    form.write_enabled = settings.value.write_enabled
    notifications.success('Configuração MCP salva', 'O toggle tem efeito imediato.')
  } catch (err) {
    error.value = apiErrorMessage(err)
  } finally {
    saving.value = false
  }
}

async function loadAudit(): Promise<void> {
  auditLoading.value = true
  try {
    const response = await listMcpAudit({
      tool: auditFilters.tool || undefined,
      result: auditFilters.result || undefined,
    })
    audits.value = response.results
  } catch (err) {
    notifications.error('Falha ao carregar auditoria', apiErrorMessage(err))
  } finally {
    auditLoading.value = false
  }
}

async function copyEndpoint(): Promise<void> {
  try {
    await navigator.clipboard.writeText(endpoint.value)
    notifications.success('Endpoint copiado')
  } catch {
    notifications.warning('Copie manualmente', endpoint.value)
  }
}

onMounted(async () => {
  await load()
  await loadAudit()
})
</script>

<template>
  <div>
    <PageHeader
      title="Servidor MCP"
      subtitle="Habilite o acesso de assistentes de IA com identidade de serviço, escopos e auditoria."
    >
      <template #actions>
        <Button label="Atualizar" icon="pi pi-refresh" outlined @click="load" />
      </template>
    </PageHeader>

    <div v-if="loading" class="card muted">
      <i class="pi pi-spin pi-spinner"></i> Carregando configuração…
    </div>
    <template v-else-if="settings">
      <div class="detail-grid">
        <section class="card">
          <div class="card-title"><h3>Configuração</h3></div>
          <div class="alert info">
            Endpoint: <code>{{ endpoint }}</code>
            <Button icon="pi pi-copy" text size="small" aria-label="Copiar endpoint" @click="copyEndpoint" />
          </div>

          <div class="flex align-center justify-between mt-4">
            <div>
              <strong>Servidor MCP habilitado</strong>
              <p class="muted" style="margin: 2px 0 0; font-size: 0.8rem">
                Enquanto desabilitado, todas as chamadas são recusadas imediatamente.
              </p>
            </div>
            <ToggleSwitch v-model="form.enabled" data-test="mcp-enabled" />
          </div>

          <div class="flex align-center justify-between mt-4">
            <div>
              <strong>Ferramentas de escrita</strong>
              <p class="muted" style="margin: 2px 0 0; font-size: 0.8rem">
                Criação de solicitações e mudança de situação via IA.
              </p>
            </div>
            <ToggleSwitch v-model="form.write_enabled" data-test="mcp-write" />
          </div>

          <div class="field mt-4">
            <label for="mcp-user">Usuário de serviço *</label>
            <Select
              id="mcp-user"
              v-model="form.service_user"
              :options="serviceUsers"
              option-label="display_name"
              option-value="id"
              placeholder="Selecione um usuário de serviço"
            >
              <template #option="{ option }">
                <div>
                  <strong>{{ option.display_name }}</strong>
                  <small class="muted" style="display: block">
                    {{ option.email }} · {{ option.role }}
                  </small>
                </div>
              </template>
            </Select>
            <small v-if="serviceUsers.length === 0" class="text-danger">
              Crie um usuário de serviço em “Usuários” e marque a opção de usuário dedicado.
            </small>
          </div>

          <div v-if="form.enabled && !canEnable" class="alert warning mt-2">
            Configure um usuário de serviço antes de habilitar o servidor MCP.
          </div>
          <div v-if="error" class="alert error mt-2">{{ error }}</div>
          <div class="flex gap-2 mt-4">
            <Button label="Salvar configuração" icon="pi pi-check" :loading="saving" @click="save" />
          </div>

          <div class="alert warning mt-4">
            A rotação da credencial é feita em “Chaves de API”: revogue a chave atual do usuário de
            serviço e crie outra. A credencial anterior deixa de funcionar imediatamente.
          </div>
        </section>

        <aside class="card">
          <div class="card-title"><h3>Como conectar</h3></div>
          <p class="muted" style="font-size: 0.84rem">
            Use um cliente MCP com transporte HTTP e autentique com a chave de API do usuário de
            serviço no cabeçalho <code>X-API-Key</code> (ou <code>Authorization: Bearer</code>).
          </p>
          <pre class="json-block">{
  "mcpServers": {
    "cmms-senai": {
      "url": "{{ endpoint }}",
      "headers": {
        "X-API-Key": "&lt;chave do usuário de serviço&gt;"
      }
    }
  }
}</pre>
          <p class="muted" style="font-size: 0.75rem">
            Ferramentas disponíveis: list_assets, list_orders, get_dashboard_summary,
            create_request, update_order_status.
          </p>
        </aside>
      </div>

      <section class="card">
        <div class="card-title">
          <h3>Auditoria de chamadas</h3>
          <div class="flex gap-2 flex-wrap">
            <Select
              v-model="auditFilters.tool"
              :options="toolOptions"
              option-label="label"
              option-value="value"
              placeholder="Ferramenta"
              show-clear
              size="small"
              @change="loadAudit"
            />
            <Select
              v-model="auditFilters.result"
              :options="resultOptions"
              option-label="label"
              option-value="value"
              placeholder="Resultado"
              show-clear
              size="small"
              @change="loadAudit"
            />
            <Button icon="pi pi-refresh" text @click="loadAudit" />
          </div>
        </div>
        <div class="table-wrap">
          <DataTable :value="audits" :loading="auditLoading" data-key="id" size="small" responsive-layout="scroll">
            <Column header="Data" style="width: 180px">
              <template #body="{ data: row }">{{ formatDateTime(row.created_at) }}</template>
            </Column>
            <Column header="Ferramenta">
              <template #body="{ data: row }"><code>{{ row.tool }}</code></template>
            </Column>
            <Column header="Usuário">
              <template #body="{ data: row }">{{ row.service_user_email ?? '—' }}</template>
            </Column>
            <Column header="Resultado" style="width: 120px">
              <template #body="{ data: row }">
                <span class="badge" :class="resultBadge(row.result)">{{ row.result }}</span>
              </template>
            </Column>
            <Column header="Duração" style="width: 100px">
              <template #body="{ data: row }">{{ row.duration_ms }} ms</template>
            </Column>
            <Column header="Detalhe" class="hide-mobile">
              <template #body="{ data: row }">
                <small class="muted">{{ row.detail || '—' }}</small>
              </template>
            </Column>
            <template #empty>
              <EmptyState message="Nenhuma chamada MCP registrada." icon="pi pi-microchip-ai" />
            </template>
          </DataTable>
        </div>
      </section>
    </template>
    <div v-else class="card">
      <EmptyState :message="error || 'Não foi possível carregar a configuração do MCP.'" />
    </div>
  </div>
</template>
