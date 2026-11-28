<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Select from 'primevue/select'
import ToggleSwitch from 'primevue/toggleswitch'

import { getMcpSettings, listMcpAudit, listMcpTools, listUsers, updateMcpSettings } from '@/api/admin'
import { errorMessage } from '@/api/client'
import type { McpSettings, User } from '@/types/models'

interface McpAuditEntry {
  id: number
  tool: string
  params: Record<string, unknown>
  service_user_email: string | null
  success: boolean
  detail: string
  created_at: string
}

interface McpForm {
  enabled: boolean
  write_enabled: boolean
  service_user: number | null
}

interface ServiceUserOption {
  label: string
  value: number
}

type AuditResult = 'all' | 'true' | 'false'

const settings = ref<McpSettings | null>(null)
const tools = ref<{ name: string; description: string }[]>([])
const users = ref<User[]>([])

const loading = ref(false)
const error = ref('')

const form = ref<McpForm>({ enabled: false, write_enabled: false, service_user: null })
const saving = ref(false)
const saveError = ref('')
const saveMessage = ref('')

const audit = ref<McpAuditEntry[]>([])
const auditLoading = ref(false)
const auditError = ref('')
const auditTool = ref('')
const auditResult = ref<AuditResult>('all')

const auditResultOptions: { label: string; value: AuditResult }[] = [
  { label: 'Todos', value: 'all' },
  { label: 'Sucesso', value: 'true' },
  { label: 'Falha', value: 'false' },
]

const serviceUserOptions = computed<ServiceUserOption[]>(() =>
  users.value.map((user) => ({
    label: user.full_name ? `${user.full_name} (${user.email})` : user.email,
    value: user.id,
  })),
)

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const [settingsData, usersData, toolsData] = await Promise.all([
      getMcpSettings(),
      listUsers(),
      listMcpTools(),
    ])
    settings.value = settingsData
    form.value = {
      enabled: settingsData.enabled,
      write_enabled: settingsData.write_enabled,
      service_user: settingsData.service_user,
    }
    users.value = usersData.results
    tools.value = toolsData
  } catch (err) {
    error.value = errorMessage(err, 'Não foi possível carregar as configurações do servidor MCP.')
  } finally {
    loading.value = false
  }
}

async function loadAudit(): Promise<void> {
  auditLoading.value = true
  auditError.value = ''

  const params: { tool?: string; success?: string } = {}
  const tool = auditTool.value.trim()
  if (tool) params.tool = tool
  if (auditResult.value !== 'all') params.success = auditResult.value

  try {
    const data = await listMcpAudit(params)
    audit.value = data.results
  } catch (err) {
    auditError.value = errorMessage(err, 'Não foi possível carregar a auditoria do servidor MCP.')
  } finally {
    auditLoading.value = false
  }
}

async function save(): Promise<void> {
  saveError.value = ''
  saveMessage.value = ''

  if (form.value.enabled && form.value.service_user === null) {
    saveError.value = 'Selecione um usuário de serviço antes de habilitar o servidor MCP.'
    return
  }

  saving.value = true
  try {
    const updated = await updateMcpSettings({
      enabled: form.value.enabled,
      write_enabled: form.value.write_enabled,
      service_user: form.value.service_user,
    })
    settings.value = updated
    form.value = {
      enabled: updated.enabled,
      write_enabled: updated.write_enabled,
      service_user: updated.service_user,
    }
    saveMessage.value = 'Configuração do servidor MCP salva com sucesso.'
  } catch (err) {
    saveError.value = errorMessage(err, 'Não foi possível salvar a configuração do servidor MCP.')
  } finally {
    saving.value = false
  }
}

function formatDateTime(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('pt-BR')
}

onMounted(() => {
  void load()
  void loadAudit()
})
</script>

<template>
  <div class="stack" style="gap: 1.25rem">
    <div class="card">
      <div class="card__title">
        <h2>Servidor MCP</h2>
        <span v-if="settings" class="small muted">
          Atualizado em {{ formatDateTime(settings.updated_at) }}
        </span>
      </div>

      <Message v-if="error" severity="error" :closable="false" style="margin-bottom: 0.85rem">
        {{ error }}
      </Message>
      <Message v-if="saveError" severity="error" :closable="false" style="margin-bottom: 0.85rem">
        {{ saveError }}
      </Message>
      <Message v-if="saveMessage" severity="success" :closable="false" style="margin-bottom: 0.85rem">
        {{ saveMessage }}
      </Message>

      <div v-if="loading" class="empty-state">Carregando configurações…</div>
      <template v-else>
        <div class="grid grid--2">
          <div class="field">
            <label for="mcp-enabled">Habilitar servidor MCP</label>
            <ToggleSwitch v-model="form.enabled" input-id="mcp-enabled" />
          </div>

          <div class="field">
            <label for="mcp-write">Permitir escrita</label>
            <ToggleSwitch v-model="form.write_enabled" input-id="mcp-write" :disabled="!form.enabled" />
          </div>

          <div class="field">
            <label for="mcp-service-user">Usuário de serviço</label>
            <Select
              input-id="mcp-service-user"
              v-model="form.service_user"
              :options="serviceUserOptions"
              option-label="label"
              option-value="value"
              placeholder="Selecione um usuário"
              style="width: 100%"
            />
          </div>
        </div>

        <p class="small muted" style="margin-top: 0.6rem">
          O usuário de serviço é obrigatório para habilitar o servidor MCP.
        </p>

        <div class="actions" style="margin-top: 0.85rem">
          <Button label="Salvar configuração" icon="pi pi-save" :loading="saving" @click="save" />
        </div>
      </template>
    </div>

    <div class="card">
      <div class="card__title">
        <h2>Ferramentas MCP</h2>
        <span class="small muted">{{ tools.length }} disponíveis</span>
      </div>

      <div v-if="tools.length === 0" class="empty-state">Nenhuma ferramenta MCP disponível.</div>
      <div v-else class="grid grid--3">
        <div
          v-for="tool in tools"
          :key="tool.name"
          class="section-item"
          style="flex-direction: column; align-items: flex-start; cursor: default"
        >
          <strong>{{ tool.name }}</strong>
          <span class="small muted">{{ tool.description }}</span>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card__title">
        <h2>Auditoria de uso</h2>
        <Button
          label="Atualizar"
          icon="pi pi-refresh"
          text
          severity="secondary"
          size="small"
          :loading="auditLoading"
          @click="loadAudit"
        />
      </div>

      <div class="filters" style="margin-bottom: 0.85rem">
        <div class="field">
          <label for="mcp-audit-tool">Ferramenta</label>
          <InputText
            id="mcp-audit-tool"
            v-model="auditTool"
            placeholder="Filtrar por ferramenta"
            @keyup.enter="loadAudit"
          />
        </div>
        <div class="field">
          <label for="mcp-audit-result">Resultado</label>
          <Select
            input-id="mcp-audit-result"
            v-model="auditResult"
            :options="auditResultOptions"
            option-label="label"
            option-value="value"
            style="width: 100%"
            @change="loadAudit"
          />
        </div>
        <Button label="Filtrar" icon="pi pi-filter" severity="secondary" @click="loadAudit" />
      </div>

      <Message v-if="auditError" severity="error" :closable="false" style="margin-bottom: 0.85rem">
        {{ auditError }}
      </Message>

      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Ferramenta</th>
              <th>Usuário</th>
              <th>Resultado</th>
              <th>Detalhe</th>
              <th>Data</th>
            </tr>
          </thead>
          <tbody>
            <template v-if="auditLoading">
              <tr>
                <td colspan="5" class="muted">Carregando auditoria…</td>
              </tr>
            </template>
            <template v-else-if="audit.length === 0">
              <tr>
                <td colspan="5" class="muted">Nenhum registro de auditoria encontrado.</td>
              </tr>
            </template>
            <template v-else>
              <tr v-for="entry in audit" :key="entry.id">
                <td>{{ entry.tool }}</td>
                <td>{{ entry.service_user_email || '—' }}</td>
                <td>
                  <span class="badge" :class="entry.success ? 'badge--success' : 'badge--danger'">
                    {{ entry.success ? 'Sucesso' : 'Falha' }}
                  </span>
                </td>
                <td>{{ entry.detail || '—' }}</td>
                <td>{{ formatDateTime(entry.created_at) }}</td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
