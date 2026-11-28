<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Select from 'primevue/select'
import ToggleSwitch from 'primevue/toggleswitch'

import { getMqttSettings, updateMqttSettings, type MqttSettingsPayload } from '@/api/admin'
import { errorMessage } from '@/api/client'
import type { MqttSettings } from '@/types/models'

interface MqttForm {
  enabled: boolean
  broker_url: string
  username: string
  password: string
  topic_filter: string
  qos: number
}

const qosOptions = [
  { label: '0 — no máximo uma vez', value: 0 },
  { label: '1 — ao menos uma vez', value: 1 },
  { label: '2 — exatamente uma vez', value: 2 },
]

const settings = ref<MqttSettings | null>(null)
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const saveError = ref('')
const saveMessage = ref('')

const form = ref<MqttForm>({
  enabled: false,
  broker_url: '',
  username: '',
  password: '',
  topic_filter: '#',
  qos: 0,
})

const statusLabel = computed(() => {
  const status = settings.value?.connection_status ?? 'desabilitado'
  const labels: Record<string, string> = {
    desabilitado: 'Desabilitado',
    conectando: 'Conectando…',
    conectado: 'Conectado',
    erro: 'Erro de conexão',
  }
  return labels[status] ?? status
})

const statusClass = computed(() => {
  const status = settings.value?.connection_status ?? 'desabilitado'
  if (status === 'conectado') return 'badge--success'
  if (status === 'erro') return 'badge--danger'
  if (status === 'conectando') return 'badge--warning'
  return ''
})

function applySettings(data: MqttSettings): void {
  settings.value = data
  form.value = {
    enabled: data.enabled,
    broker_url: data.broker_url,
    username: data.username,
    password: '',
    topic_filter: data.topic_filter || '#',
    qos: data.qos,
  }
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    applySettings(await getMqttSettings())
  } catch (requestError) {
    error.value = errorMessage(requestError, 'Não foi possível carregar a configuração MQTT.')
  } finally {
    loading.value = false
  }
}

async function save(): Promise<void> {
  saveError.value = ''
  saveMessage.value = ''

  if (form.value.enabled && !form.value.broker_url.trim()) {
    saveError.value = 'Informe a URL do broker (ex.: ws://20.25.177.183:80/mqtt) para habilitar.'
    return
  }

  saving.value = true
  try {
    const payload: MqttSettingsPayload = {
      enabled: form.value.enabled,
      broker_url: form.value.broker_url.trim(),
      username: form.value.username.trim(),
      topic_filter: form.value.topic_filter.trim() || '#',
      qos: form.value.qos,
    }
    if (form.value.password) payload.password = form.value.password

    applySettings(await updateMqttSettings(payload))
    saveMessage.value =
      'Configuração salva. A conexão é aplicada pelo supervisor em poucos segundos.'
  } catch (requestError) {
    saveError.value = errorMessage(requestError, 'Não foi possível salvar a configuração.')
  } finally {
    saving.value = false
  }
}

function formatDateTime(value: string | null): string {
  return value ? new Date(value).toLocaleString('pt-BR') : '—'
}

onMounted(load)
</script>

<template>
  <section class="card">
    <div class="card__title">
      <h2>Conexão MQTT / IIoT</h2>
      <div class="row">
        <span class="badge" :class="statusClass">{{ statusLabel }}</span>
        <Button label="Atualizar status" icon="pi pi-refresh" text severity="secondary" @click="load" />
      </div>
    </div>

    <Message v-if="error" severity="error" :closable="false">{{ error }}</Message>

    <div v-if="loading" class="muted small">Carregando configuração…</div>

    <form v-else class="stack" @submit.prevent="save">
      <Message v-if="saveError" severity="error" :closable="false">{{ saveError }}</Message>
      <Message v-if="saveMessage" severity="success" :closable="false">{{ saveMessage }}</Message>

      <div class="field">
        <label for="mqtt-enabled">Habilitar conexão MQTT</label>
        <ToggleSwitch v-model="form.enabled" input-id="mqtt-enabled" />
        <small class="muted small">
          O backend mantém um WebSocket ativo com o broker e grava todas as mensagens por
          tópico e ativo.
        </small>
      </div>

      <div class="field">
        <label for="mqtt-url">URL do broker</label>
        <InputText
          id="mqtt-url"
          v-model="form.broker_url"
          placeholder="ws://20.25.177.183:80/mqtt"
        />
        <small class="muted small">
          Aceita ws://, wss://, mqtt:// e mqtts://. Para WebSocket informe o caminho
          (ex.: /mqtt).
        </small>
      </div>

      <div class="grid grid--2">
        <div class="field">
          <label for="mqtt-user">Usuário (opcional)</label>
          <InputText id="mqtt-user" v-model="form.username" autocomplete="off" />
        </div>
        <div class="field">
          <label for="mqtt-password">Senha (opcional)</label>
          <InputText
            id="mqtt-password"
            v-model="form.password"
            type="password"
            autocomplete="new-password"
            :placeholder="settings?.has_password ? 'Senha configurada — deixe vazio para manter' : 'Sem senha'"
          />
        </div>
      </div>

      <div class="grid grid--2">
        <div class="field">
          <label for="mqtt-filter">Filtro de tópicos</label>
          <InputText id="mqtt-filter" v-model="form.topic_filter" placeholder="cmms/#" />
          <small class="muted small">Use <code>#</code> para receber todos os tópicos.</small>
        </div>
        <div class="field">
          <label for="mqtt-qos">QoS</label>
          <Select
            input-id="mqtt-qos"
            v-model="form.qos"
            :options="qosOptions"
            option-label="label"
            option-value="value"
          />
        </div>
      </div>

      <div class="stack small">
        <div><strong>Última conexão:</strong> {{ formatDateTime(settings?.last_connected_at ?? null) }}</div>
        <div><strong>Última mensagem:</strong> {{ formatDateTime(settings?.last_message_at ?? null) }}</div>
        <div v-if="settings?.last_error" class="badge badge--danger">
          {{ settings.last_error }}
        </div>
      </div>

      <div class="actions">
        <Button type="submit" label="Salvar configuração" icon="pi pi-check" :loading="saving" />
      </div>
    </form>
  </section>
</template>
