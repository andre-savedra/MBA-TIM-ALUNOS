<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import Button from 'primevue/button'
import Checkbox from 'primevue/checkbox'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import MultiSelect from 'primevue/multiselect'
import { useConfirm } from 'primevue/useconfirm'

import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import { apiErrorMessage } from '@/api/http'
import {
  createReport,
  deleteReport,
  listAllReports,
  updateReport,
} from '@/api/integrations'
import type { PowerBiReport } from '@/api/types'
import { useNotificationsStore } from '@/stores/notifications'

const notifications = useNotificationsStore()
const confirm = useConfirm()

const reports = ref<PowerBiReport[]>([])
const loading = ref(true)
const dialogVisible = ref(false)
const editing = ref<PowerBiReport | null>(null)
const saving = ref(false)
const formError = ref('')

const form = reactive({
  name: '',
  workspace_id: '',
  report_id: '',
  authorized_roles: ['admin'] as string[],
  is_active: true,
})

const roleOptions = [
  { label: 'Administrador', value: 'admin' },
  { label: 'Manutenção', value: 'manutencao' },
  { label: 'Operador', value: 'operador' },
  { label: 'Analista de manutenção', value: 'analista_manutencao' },
]

function roleLabels(roles: string[]): string {
  return roles
    .map((role) => roleOptions.find((option) => option.value === role)?.label ?? role)
    .join(', ')
}

async function load(): Promise<void> {
  loading.value = true
  try {
    reports.value = await listAllReports()
  } catch (error) {
    notifications.error('Falha ao carregar relatórios', apiErrorMessage(error))
  } finally {
    loading.value = false
  }
}

function openCreate(): void {
  editing.value = null
  form.name = ''
  form.workspace_id = ''
  form.report_id = ''
  form.authorized_roles = ['admin']
  form.is_active = true
  formError.value = ''
  dialogVisible.value = true
}

function openEdit(report: PowerBiReport): void {
  editing.value = report
  form.name = report.name
  form.workspace_id = report.workspace_id
  form.report_id = report.report_id
  form.authorized_roles = [...report.authorized_roles]
  form.is_active = report.is_active
  formError.value = ''
  dialogVisible.value = true
}

async function save(): Promise<void> {
  saving.value = true
  formError.value = ''
  try {
    const payload = {
      name: form.name,
      workspace_id: form.workspace_id,
      report_id: form.report_id,
      authorized_roles: form.authorized_roles,
      is_active: form.is_active,
    }
    if (editing.value) {
      await updateReport(editing.value.id, payload)
      notifications.success('Relatório atualizado')
    } else {
      await createReport(payload)
      notifications.success('Relatório cadastrado')
    }
    dialogVisible.value = false
    await load()
  } catch (error) {
    formError.value = apiErrorMessage(error)
  } finally {
    saving.value = false
  }
}

function remove(report: PowerBiReport): void {
  confirm.require({
    message: `Remover o relatório "${report.name}"? Os perfis deixam de vê-lo imediatamente.`,
    header: 'Remover relatório',
    icon: 'pi pi-trash',
    acceptLabel: 'Remover',
    rejectLabel: 'Cancelar',
    accept: async () => {
      try {
        await deleteReport(report.id)
        notifications.success('Relatório removido')
        await load()
      } catch (error) {
        notifications.error('Não foi possível remover', apiErrorMessage(error))
      }
    },
  })
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader
      title="Relatórios Power BI"
      subtitle="Cadastre relatórios e defina quais perfis podem visualizá-los."
    >
      <template #actions>
        <Button label="Novo relatório" icon="pi pi-plus" @click="openCreate" />
      </template>
    </PageHeader>

    <section class="card">
      <div class="table-wrap">
        <DataTable :value="reports" :loading="loading" data-key="id" size="small" responsive-layout="scroll">
          <Column header="Nome">
            <template #body="{ data: row }">
              <strong>{{ row.name }}</strong>
              <small class="muted" style="display: block">Report ID: {{ row.report_id }}</small>
            </template>
          </Column>
          <Column header="Workspace" style="width: 200px">
            <template #body="{ data: row }"><code>{{ row.workspace_id }}</code></template>
          </Column>
          <Column header="Perfis autorizados">
            <template #body="{ data: row }">{{ roleLabels(row.authorized_roles) }}</template>
          </Column>
          <Column header="Ativo" style="width: 90px">
            <template #body="{ data: row }">
              <span class="badge" :class="row.is_active ? 'ontime' : 'neutral'">
                {{ row.is_active ? 'Sim' : 'Não' }}
              </span>
            </template>
          </Column>
          <Column header="" style="width: 120px">
            <template #body="{ data: row }">
              <div class="table-actions">
                <Button icon="pi pi-pencil" text size="small" aria-label="Editar" @click="openEdit(row)" />
                <Button icon="pi pi-trash" text size="small" severity="danger" aria-label="Remover" @click="remove(row)" />
              </div>
            </template>
          </Column>
          <template #empty>
            <EmptyState message="Nenhum relatório configurado." icon="pi pi-chart-bar" />
          </template>
        </DataTable>
      </div>
    </section>

    <Dialog
      v-model:visible="dialogVisible"
      :header="editing ? 'Editar relatório' : 'Novo relatório'"
      modal
      :style="{ width: '560px' }"
    >
      <form class="dialog-form" @submit.prevent="save">
        <div class="field">
          <label for="report-name">Nome *</label>
          <InputText id="report-name" v-model="form.name" />
        </div>
        <div class="field">
          <label for="workspace-id">Workspace ID *</label>
          <InputText id="workspace-id" v-model="form.workspace_id" />
        </div>
        <div class="field">
          <label for="report-id">Report ID *</label>
          <InputText id="report-id" v-model="form.report_id" />
        </div>
        <div class="field">
          <label for="report-roles">Perfis autorizados *</label>
          <MultiSelect
            id="report-roles"
            v-model="form.authorized_roles"
            :options="roleOptions"
            option-label="label"
            option-value="value"
            display="chip"
          />
        </div>
        <label class="flex align-center gap-2">
          <Checkbox v-model="form.is_active" binary />
          Relatório ativo
        </label>
        <div v-if="formError" class="alert error">{{ formError }}</div>
        <div class="flex gap-2">
          <Button type="submit" label="Salvar" icon="pi pi-check" :loading="saving" />
          <Button label="Cancelar" text type="button" @click="dialogVisible = false" />
        </div>
      </form>
    </Dialog>
  </div>
</template>
