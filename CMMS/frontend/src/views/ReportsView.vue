<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import Button from 'primevue/button'

import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import { listReports } from '@/api/integrations'
import { apiErrorMessage } from '@/api/http'
import type { PowerBiReport } from '@/api/types'
import { useNotificationsStore } from '@/stores/notifications'

const router = useRouter()
const notifications = useNotificationsStore()

const reports = ref<PowerBiReport[]>([])
const loading = ref(true)

const roleLabels: Record<string, string> = {
  admin: 'Administrador',
  manutencao: 'Manutenção',
  operador: 'Operador',
  analista_manutencao: 'Analista',
}

async function load(): Promise<void> {
  loading.value = true
  try {
    reports.value = await listReports()
  } catch (error) {
    notifications.error('Falha ao carregar relatórios', apiErrorMessage(error))
  } finally {
    loading.value = false
  }
}

function openReport(report: PowerBiReport): void {
  void router.push({ name: 'report-embed', params: { id: report.id } })
}

onMounted(load)
</script>

<template>
  <div>
    <PageHeader
      title="Relatórios"
      subtitle="Relatórios gerenciais do Power BI disponíveis para o seu perfil."
    >
      <template #actions>
        <Button label="Atualizar" icon="pi pi-refresh" outlined @click="load" />
      </template>
    </PageHeader>

    <div v-if="loading" class="card muted">
      <i class="pi pi-spin pi-spinner"></i> Carregando relatórios…
    </div>
    <EmptyState
      v-else-if="reports.length === 0"
      message="Nenhum relatório autorizado para o seu perfil."
      hint="O administrador configura os relatórios na área de administração."
      icon="pi pi-chart-pie"
    />
    <div v-else class="stat-grid" style="grid-template-columns: repeat(auto-fill, minmax(280px, 1fr))">
      <button
        v-for="report in reports"
        :key="report.id"
        type="button"
        class="card"
        style="text-align: left; cursor: pointer; font-family: inherit"
        data-test="report-card"
        @click="openReport(report)"
      >
        <div class="stat-icon"><i class="pi pi-chart-bar"></i></div>
        <h3 style="margin: 12px 0 4px">{{ report.name }}</h3>
        <p class="muted" style="margin: 0 0 10px; font-size: 0.8rem">
          Workspace {{ report.workspace_id }}
        </p>
        <div class="flex gap-2 flex-wrap">
          <span v-for="role in report.authorized_roles" :key="role" class="badge neutral">
            {{ roleLabels[role] ?? role }}
          </span>
        </div>
        <div class="flex align-center gap-2 mt-4" style="color: var(--cmms-primary)">
          <span>Abrir relatório</span>
          <i class="pi pi-arrow-right"></i>
        </div>
      </button>
    </div>
  </div>
</template>
