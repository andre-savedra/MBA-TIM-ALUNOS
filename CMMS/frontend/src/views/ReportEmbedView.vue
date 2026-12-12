<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Button from 'primevue/button'
import { factories, models, service, type Embed } from 'powerbi-client'

import PageHeader from '@/components/PageHeader.vue'
import { getEmbedToken, getReport } from '@/api/integrations'
import { apiErrorMessage } from '@/api/http'
import type { PowerBiReport } from '@/api/types'
const route = useRoute()
const router = useRouter()
const report = ref<PowerBiReport | null>(null)
const loading = ref(true)
const error = ref('')
const unavailableLink = ref('')
const fullscreen = ref(false)
const container = ref<HTMLElement | null>(null)

const powerbi = new service.Service(
  factories.hpmFactory,
  factories.wpmpFactory,
  factories.routerFactory,
)

let embedded: Embed | null = null

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  unavailableLink.value = ''
  try {
    report.value = await getReport(String(route.params.id))
    const response = await getEmbedToken(report.value.id)
    if (response.status === 200) {
      const data = response.data
      if (container.value) {
        embedded = powerbi.embed(container.value, {
          type: 'report',
          id: report.value.report_id,
          embedUrl: data.embed_url,
          accessToken: data.embed_token,
          tokenType: models.TokenType.Embed,
          settings: {
            panes: { filters: { visible: true } },
            background: models.BackgroundType.Transparent,
          },
        })
      }
    } else if (response.status === 503) {
      error.value =
        'A integração com o Power BI não está configurada neste ambiente. Fale com o administrador.'
      unavailableLink.value = report.value
        ? `https://app.powerbi.com/groups/${report.value.workspace_id}/reports/${report.value.report_id}`
        : ''
    } else if (response.status === 409) {
      error.value = 'Este relatório está temporariamente indisponível.'
      unavailableLink.value = response.data.embed_url ?? ''
    } else if (response.status === 403) {
      error.value = 'Seu perfil perdeu acesso a este relatório.'
    } else {
      error.value = response.data.detail ?? 'Relatório indisponível no momento.'
      unavailableLink.value = response.data.embed_url ?? ''
    }
  } catch (err: any) {
    if (err?.response?.status === 403) {
      error.value = 'Seu perfil não tem acesso a este relatório.'
    } else if (err?.response?.status === 404) {
      error.value = 'Relatório não encontrado.'
    } else if (err?.response?.status === 503) {
      error.value =
        'A integração com o Power BI não está configurada neste ambiente. Fale com o administrador.'
    } else {
      error.value = apiErrorMessage(err)
    }
  } finally {
    loading.value = false
  }
}

function toggleFullscreen(): void {
  fullscreen.value = !fullscreen.value
}

async function openDirect(): Promise<void> {
  if (unavailableLink.value) window.open(unavailableLink.value, '_blank', 'noopener')
}

onMounted(load)
onBeforeUnmount(() => {
  ;(embedded as unknown as { reset?: () => void } | null)?.reset?.()
})
</script>

<template>
  <div>
    <PageHeader
      :title="report?.name ?? 'Relatório'"
      subtitle="Relatório incorporado do Power BI."
    >
      <template #actions>
        <Button label="Voltar" icon="pi pi-arrow-left" text @click="router.push({ name: 'reports' })" />
        <Button
          :label="fullscreen ? 'Sair da tela cheia' : 'Tela cheia'"
          :icon="fullscreen ? 'pi pi-window-minimize' : 'pi pi-window-maximize'"
          outlined
          @click="toggleFullscreen"
        />
      </template>
    </PageHeader>

    <div v-if="loading" class="card muted">
      <i class="pi pi-spin pi-spinner"></i> Preparando relatório…
    </div>
    <div v-else-if="error" class="card">
      <div class="empty-state">
        <i class="pi pi-exclamation-triangle" style="font-size: 2rem"></i>
        <h3 style="margin: 6px 0">Relatório indisponível</h3>
        <p>{{ error }}</p>
        <div class="flex gap-2">
          <Button label="Tentar novamente" icon="pi pi-refresh" @click="load" />
          <Button
            v-if="unavailableLink"
            label="Abrir no Power BI"
            icon="pi pi-external-link"
            outlined
            @click="openDirect"
          />
        </div>
      </div>
    </div>
    <div v-show="!error && !loading" class="report-frame" :class="{ fullscreen }" data-test="report-frame">
      <div ref="container" style="width: 100%; height: 100%; min-height: 70vh"></div>
    </div>
  </div>
</template>
