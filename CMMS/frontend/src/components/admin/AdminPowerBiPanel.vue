<script setup lang="ts">
import { onMounted, ref } from 'vue'
import Button from 'primevue/button'
import Checkbox from 'primevue/checkbox'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import ToggleSwitch from 'primevue/toggleswitch'

import { createReport, deleteReport, listReports, updateReport } from '@/api/powerbi'
import { errorMessage } from '@/api/client'
import type { PowerBiReport, Role } from '@/types/models'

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

interface ReportForm {
  name: string
  workspace_id: string
  report_id: string
  allowed_roles: Role[]
  is_active: boolean
}

function emptyForm(): ReportForm {
  return { name: '', workspace_id: '', report_id: '', allowed_roles: [], is_active: true }
}

const reports = ref<PowerBiReport[]>([])
const loading = ref(false)
const error = ref('')

const dialogVisible = ref(false)
const saving = ref(false)
const formError = ref('')
const editingId = ref<number | null>(null)
const form = ref<ReportForm>(emptyForm())

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const data = await listReports()
    reports.value = data.results
  } catch (err) {
    error.value = errorMessage(err, 'Não foi possível carregar os relatórios do Power BI.')
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  editingId.value = null
  form.value = emptyForm()
  formError.value = ''
  dialogVisible.value = true
}

function openEdit(report: PowerBiReport): void {
  editingId.value = report.id
  form.value = {
    name: report.name,
    workspace_id: report.workspace_id,
    report_id: report.report_id,
    allowed_roles: [...report.allowed_roles],
    is_active: report.is_active,
  }
  formError.value = ''
  dialogVisible.value = true
}

async function submit(): Promise<void> {
  formError.value = ''

  const name = form.value.name.trim()
  const workspaceId = form.value.workspace_id.trim()
  const reportId = form.value.report_id.trim()

  if (!name || !workspaceId || !reportId) {
    formError.value = 'Preencha nome, workspace e identificador do relatório.'
    return
  }

  saving.value = true
  try {
    const payload = {
      name,
      workspace_id: workspaceId,
      report_id: reportId,
      allowed_roles: [...form.value.allowed_roles],
      is_active: form.value.is_active,
    }

    if (editingId.value === null) {
      await createReport(payload)
    } else {
      await updateReport(editingId.value, payload)
    }

    dialogVisible.value = false
    await load()
  } catch (err) {
    formError.value = errorMessage(err, 'Não foi possível salvar o relatório.')
  } finally {
    saving.value = false
  }
}

async function remove(report: PowerBiReport): Promise<void> {
  if (!window.confirm(`Excluir o relatório "${report.name}"? Esta ação não pode ser desfeita.`)) {
    return
  }

  error.value = ''
  try {
    await deleteReport(report.id)
    await load()
  } catch (err) {
    error.value = errorMessage(err, 'Não foi possível excluir o relatório.')
  }
}

onMounted(() => {
  void load()
})
</script>

<template>
  <div class="card">
    <div class="card__title">
      <h2>Relatórios Power BI</h2>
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
        <Button label="Novo relatório" icon="pi pi-plus" size="small" @click="openCreate" />
      </div>
    </div>

    <Message v-if="error" severity="error" :closable="false" style="margin-bottom: 0.85rem">
      {{ error }}
    </Message>

    <div v-if="loading" class="empty-state">Carregando relatórios…</div>
    <div v-else-if="reports.length === 0" class="empty-state">
      Nenhum relatório do Power BI cadastrado.
    </div>
    <div v-else class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th>Nome</th>
            <th>Workspace</th>
            <th>Relatório</th>
            <th>Perfis autorizados</th>
            <th>Ativo</th>
            <th>Ações</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="report in reports" :key="report.id">
            <td>{{ report.name }}</td>
            <td><code>{{ report.workspace_id }}</code></td>
            <td><code>{{ report.report_id }}</code></td>
            <td>
              <div v-if="report.allowed_roles.length" class="row" style="gap: 0.3rem">
                <span v-for="role in report.allowed_roles" :key="role" class="badge badge--info">
                  {{ roleLabels[role] }}
                </span>
              </div>
              <span v-else class="muted small">Todos os perfis</span>
            </td>
            <td>
              <span class="badge" :class="report.is_active ? 'badge--success' : 'badge--danger'">
                {{ report.is_active ? 'Ativo' : 'Inativo' }}
              </span>
            </td>
            <td>
              <div class="actions">
                <Button
                  label="Editar"
                  icon="pi pi-pencil"
                  text
                  size="small"
                  severity="secondary"
                  @click="openEdit(report)"
                />
                <Button
                  label="Excluir"
                  icon="pi pi-trash"
                  text
                  size="small"
                  severity="danger"
                  @click="remove(report)"
                />
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <Dialog
      v-model:visible="dialogVisible"
      :header="editingId === null ? 'Novo relatório' : 'Editar relatório'"
      modal
      append-to="self"
      :style="{ width: '540px' }"
    >
      <Message v-if="formError" severity="error" :closable="false" style="margin-bottom: 0.85rem">
        {{ formError }}
      </Message>

      <form class="stack" @submit.prevent="submit">
        <div class="field">
          <label for="powerbi-name">Nome</label>
          <InputText id="powerbi-name" v-model="form.name" autocomplete="off" />
        </div>

        <div class="grid grid--2">
          <div class="field">
            <label for="powerbi-workspace">Workspace ID</label>
            <InputText id="powerbi-workspace" v-model="form.workspace_id" autocomplete="off" />
          </div>
          <div class="field">
            <label for="powerbi-report">Report ID</label>
            <InputText id="powerbi-report" v-model="form.report_id" autocomplete="off" />
          </div>
        </div>

        <div class="field">
          <label>Perfis autorizados</label>
          <div class="row" style="gap: 0.85rem">
            <div v-for="(role, index) in roleOptions" :key="role.value" class="row" style="gap: 0.35rem">
              <Checkbox v-model="form.allowed_roles" :value="role.value" :input-id="`powerbi-role-${index}`" />
              <label
                :for="`powerbi-role-${index}`"
                class="small"
                style="text-transform: none; letter-spacing: 0; font-weight: 500"
              >
                {{ role.label }}
              </label>
            </div>
          </div>
          <span class="small muted">Sem perfis selecionados, todos os perfis podem visualizar.</span>
        </div>

        <div class="field">
          <label for="powerbi-active">Ativo</label>
          <ToggleSwitch v-model="form.is_active" input-id="powerbi-active" />
        </div>

        <div class="actions">
          <Button type="submit" label="Salvar" icon="pi pi-check" :loading="saving" />
          <Button
            type="button"
            label="Cancelar"
            severity="secondary"
            text
            @click="dialogVisible = false"
          />
        </div>
      </form>
    </Dialog>
  </div>
</template>
