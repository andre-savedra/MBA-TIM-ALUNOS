<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import Button from 'primevue/button'
import Message from 'primevue/message'
import { useToast } from 'primevue/usetoast'

import { errorMessage } from '@/api/client'
import { embedToken, listReports } from '@/api/powerbi'
import type { PowerBiReport } from '@/types/models'

interface PowerBiClient {
  service: {
    embed: (element: HTMLElement, config: Record<string, unknown>) => unknown
  }
  models: {
    TokenType: { Embed: number }
    BackgroundType: { Transparent: number }
  }
}

const toast = useToast()

const reports = ref<PowerBiReport[]>([])
const selected = ref<PowerBiReport | null>(null)
const loading = ref(false)
const loadingReports = ref(false)
const error = ref('')
const container = ref<HTMLElement | null>(null)

async function loadReports() {
  loadingReports.value = true
  try {
    const response = await listReports()
    reports.value = response.results
    if (reports.value.length > 0) {
      await openReport(reports.value[0] as PowerBiReport)
    }
  } catch (requestError) {
    error.value = errorMessage(requestError, 'Não foi possível carregar os relatórios.')
  } finally {
    loadingReports.value = false
  }
}

async function openReport(report: PowerBiReport) {
  selected.value = report
  error.value = ''
  loading.value = true
  try {
    const embed = await embedToken(report.id)
    await nextTick()
    if (!container.value) return
    const pbi = (await import('powerbi-client')) as unknown as PowerBiClient
    container.value.innerHTML = ''
    pbi.service.embed(container.value, {
      type: 'report',
      id: embed.report_id,
      embedUrl: embed.embed_url,
      accessToken: embed.embed_token,
      tokenType: pbi.models.TokenType.Embed,
      settings: {
        panes: { filters: { visible: false }, pageNavigation: { visible: true } },
        background: pbi.models.BackgroundType.Transparent,
      },
    })
  } catch (requestError) {
    const status = (requestError as { response?: { status?: number } })?.response?.status
    error.value =
      status === 503
        ? 'O Power BI ainda não está configurado neste ambiente. Procure um administrador.'
        : status === 403
          ? 'Seu perfil não tem acesso a este relatório.'
          : errorMessage(requestError, 'Relatório indisponível no momento.')
    toast.add({ severity: 'warn', summary: 'Power BI', detail: error.value, life: 5000 })
  } finally {
    loading.value = false
  }
}

async function toggleFullscreen() {
  if (!container.value) return
  if (document.fullscreenElement) {
    await document.exitFullscreen()
  } else {
    await container.value.requestFullscreen()
  }
}

onMounted(loadReports)
</script>

<template>
  <div class="stack">
    <div class="page-header">
      <div>
        <h1>Relatórios</h1>
        <p>Indicadores gerenciais incorporados do Power BI.</p>
      </div>
      <Button
        v-if="selected"
        label="Tela cheia"
        icon="pi pi-expand"
        text
        severity="secondary"
        @click="toggleFullscreen"
      />
    </div>

    <div class="grid reports-grid">
      <section class="card">
        <div class="card__title"><h2>Relatórios disponíveis</h2></div>
        <div v-if="loadingReports" class="muted small">Carregando relatórios…</div>
        <div v-else-if="reports.length === 0" class="empty-state">
          Nenhum relatório disponível para o seu perfil.
        </div>
        <ul v-else class="section-list">
          <li
            v-for="report in reports"
            :key="report.id"
            class="section-item"
            :class="{ 'is-selected': selected?.id === report.id }"
            tabindex="0"
            @click="openReport(report)"
            @keydown.enter="openReport(report)"
          >
            <div>
              <strong>{{ report.name }}</strong>
              <div class="small muted">Workspace {{ report.workspace_id }}</div>
            </div>
            <i class="pi pi-arrow-right" aria-hidden="true" />
          </li>
        </ul>
      </section>

      <section class="card">
        <div class="card__title">
          <h2>{{ selected?.name ?? 'Relatório' }}</h2>
          <span v-if="loading" class="small muted">Carregando…</span>
        </div>

        <Message v-if="error" severity="warn" :closable="false">
          {{ error }}
          <a v-if="selected" class="small" :href="`https://app.powerbi.com/groups/${selected.workspace_id}/reports/${selected.report_id}`" target="_blank" rel="noopener">
            Abrir no Power BI
          </a>
        </Message>

        <div v-if="!selected && !loadingReports" class="empty-state">
          Selecione um relatório para visualizar.
        </div>

        <div ref="container" class="embed-frame" aria-label="Relatório incorporado do Power BI" />
      </section>
    </div>
  </div>
</template>
