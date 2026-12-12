<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import Button from 'primevue/button'
import InputNumber from 'primevue/inputnumber'
import InputText from 'primevue/inputtext'
import Password from 'primevue/password'
import Select from 'primevue/select'
import ToggleSwitch from 'primevue/toggleswitch'

import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import { apiErrorMessage } from '@/api/http'
import {
  getMqttSettings,
  testMqttConnection,
  updateMqttSettings,
} from '@/api/integrations'
import type { MqttBrokerStatus } from '@/api/types'
import { useNotificationsStore } from '@/stores/notifications'

const notifications = useNotificationsStore()

const settings = ref<MqttBrokerStatus | null>(null)
const loading = ref(true)
const saving = ref(false)
const testing = ref(false)
const error = ref('')
let statusTimer: ReturnType<typeof setInterval> | undefined

const form = reactive({
  enabled: false,
  url: '',
  username: '',
  password: '',
  clearPassword: false,
  clientId: 'cmms-senai-web',
  keepalive: 60,
  qos: 0,
  extraTopics: '',
  verifyTls: true,
})

const qosOptions = [
  { label: '0 - no máximo uma vez', value: 0 },
  { label: '1 - ao menos uma vez', value: 1 },
  { label: '2 - exatamente uma vez', value: 2 },
]

const subscribedTopics = computed(() => settings.value?.subscribed_topics ?? [])

const statusLabel = computed(() => {
  if (!settings.value) return 'Carregando'
  if (!settings.value.enabled) return 'Desabilitado'
  return settings.value.is_connected ? 'Conectado' : 'Desconectado'
})

const statusClass = computed(() => {
  if (!settings.value?.enabled) return 'neutral'
  return settings.value.is_connected ? 'ontime' : 'overdue'
})

function formatDateTime(value: string | null): string {
  if (!value) return '—'
  return new Date(value).toLocaleString('pt-BR')
}

function applySettings(data: MqttBrokerStatus): void {
  settings.value = data
  form.enabled = data.enabled
  form.url = data.url
  form.username = data.username
  form.clientId = data.client_id || 'cmms-senai-web'
  form.keepalive = data.keepalive
  form.qos = data.qos
  form.extraTopics = (data.extra_topics || []).join('\n')
  form.verifyTls = data.verify_tls
  form.clearPassword = false
  form.password = ''
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    applySettings(await getMqttSettings())
  } catch (err) {
    error.value = apiErrorMessage(err)
  } finally {
    loading.value = false
  }
}

async function refreshStatus(): Promise<void> {
  try {
    const data = await getMqttSettings()
    settings.value = {
      ...data,
      // preserva o formulário em edição; só atualiza os campos de status
    }
  } catch {
    // silencioso: o polling não deve incomodar o usuário
  }
}

async function save(): Promise<void> {
  saving.value = true
  error.value = ''
  try {
    const topics = form.extraTopics
      .split(/[\n,]/)
      .map((item) => item.trim())
      .filter(Boolean)
    const payload: Record<string, unknown> = {
      enabled: form.enabled,
      url: form.url.trim(),
      username: form.username.trim(),
      client_id: form.clientId.trim() || 'cmms-senai-web',
      keepalive: form.keepalive,
      qos: form.qos,
      extra_topics: topics,
      verify_tls: form.verifyTls,
    }
    if (form.password) payload.password = form.password
    if (form.clearPassword) payload.clear_password = true
    const data = await updateMqttSettings(payload)
    applySettings(data)
    notifications.success(
      'Broker MQTT salvo',
      data.enabled
        ? 'O backend está aplicando a conexão em segundo plano.'
        : 'A conexão foi desabilitada.',
    )
  } catch (err) {
    error.value = apiErrorMessage(err)
  } finally {
    saving.value = false
  }
}

async function testConnection(): Promise<void> {
  testing.value = true
  error.value = ''
  try {
    const response = await testMqttConnection()
    notifications.info('Teste solicitado', response.detail)
    window.setTimeout(refreshStatus, 2500)
  } catch (err) {
    error.value = apiErrorMessage(err)
  } finally {
    testing.value = false
  }
}

onMounted(async () => {
  await load()
  statusTimer = setInterval(refreshStatus, 5000)
})

onBeforeUnmount(() => {
  if (statusTimer) clearInterval(statusTimer)
})
</script>

<template>
  <div>
    <PageHeader
      title="Broker MQTT"
      subtitle="Conexão WebSocket persistente do backend com o broker da planta."
    >
      <template #actions>
        <Button label="Atualizar" icon="pi pi-refresh" outlined @click="load" />
        <Button
          label="Testar conexão"
          icon="pi pi-bolt"
          :loading="testing"
          :disabled="!settings?.url"
          @click="testConnection"
        />
        <Button
          label="Salvar"
          icon="pi pi-check"
          :loading="saving"
          data-test="mqtt-save"
          @click="save"
        />
      </template>
    </PageHeader>

    <div v-if="loading" class="card muted">
      <i class="pi pi-spin pi-spinner"></i> Carregando configuração…
    </div>
    <div v-else-if="!settings" class="card">
      <EmptyState :message="error || 'Não foi possível carregar a configuração MQTT.'" />
    </div>
    <template v-else>
      <div class="alert info">
        A conexão é mantida pelo backend e continua recebendo/gravando dados com o navegador
        fechado. Em produção mantenha <strong>uma única instância</strong> do worker MQTT.
        Credenciais são criptografadas no banco e nunca retornam pela API.
      </div>

      <div class="detail-grid mt-4">
        <section class="card">
          <div class="card-title">
            <h3>Conexão</h3>
            <span class="badge" :class="statusClass" data-test="mqtt-status">{{ statusLabel }}</span>
          </div>

          <div class="flex align-center justify-between mt-2">
            <div>
              <strong>Habilitar conexão</strong>
              <p class="muted" style="margin: 2px 0 0; font-size: 0.8rem">
                Ao salvar, o backend conecta ou reconecta imediatamente.
              </p>
            </div>
            <ToggleSwitch v-model="form.enabled" data-test="mqtt-enabled" />
          </div>

          <div class="field mt-4">
            <label for="mqtt-url">URL do broker *</label>
            <InputText
              id="mqtt-url"
              v-model="form.url"
              placeholder="ws://broker.exemplo:80/mqtt"
            />
            <small class="muted">
              Aceita <code>ws://</code>, <code>wss://</code>, <code>mqtt://</code> e
              <code>mqtts://</code>. Para WebSocket, o caminho padrão é <code>/mqtt</code>.
            </small>
          </div>

          <div class="filters-grid grid-2">
            <div class="field">
              <label for="mqtt-user">Usuário</label>
              <InputText id="mqtt-user" v-model="form.username" autocomplete="off" />
            </div>
            <div class="field">
              <label for="mqtt-password">Senha</label>
              <Password
                id="mqtt-password"
                v-model="form.password"
                :feedback="false"
                toggle-mask
                autocomplete="new-password"
                :placeholder="settings.has_password ? '•••••• (manter atual)' : 'Senha do broker'"
                :disabled="form.clearPassword"
              />
            </div>
          </div>
          <label v-if="settings.has_password" class="flex align-center gap-2 mt-2">
            <input v-model="form.clearPassword" type="checkbox" />
            Remover a senha armazenada
          </label>

          <div class="filters-grid grid-3 mt-2">
            <div class="field">
              <label for="mqtt-client-id">Client ID</label>
              <InputText id="mqtt-client-id" v-model="form.clientId" />
            </div>
            <div class="field">
              <label for="mqtt-keepalive">Keepalive (s)</label>
              <InputNumber id="mqtt-keepalive" v-model="form.keepalive" :min="10" :max="3600" />
            </div>
            <div class="field">
              <label for="mqtt-qos">QoS</label>
              <Select
                id="mqtt-qos"
                v-model="form.qos"
                :options="qosOptions"
                option-label="label"
                option-value="value"
              />
            </div>
          </div>

          <label class="flex align-center gap-2 mt-2">
            <ToggleSwitch v-model="form.verifyTls" />
            Validar certificado TLS (wss/mqtts)
          </label>

          <div class="field mt-4">
            <label for="mqtt-topics">Tópicos extras</label>
            <textarea
              id="mqtt-topics"
              v-model="form.extraTopics"
              class="p-inputtext"
              rows="3"
              placeholder="um tópico por linha, ex.: fabrica/+/status"
            ></textarea>
            <small class="muted">
              Os tópicos dos ativos cadastrados são assinados automaticamente; use este campo
              para tópicos adicionais.
            </small>
          </div>

          <div v-if="error" class="alert error mt-2">{{ error }}</div>
        </section>

        <aside class="card">
          <div class="card-title"><h3>Status do worker</h3></div>
          <div class="field mt-2">
            <label>Última conexão</label>
            <span>{{ formatDateTime(settings.last_connected_at) }}</span>
          </div>
          <div class="field mt-2">
            <label>Última desconexão</label>
            <span>{{ formatDateTime(settings.last_disconnected_at) }}</span>
          </div>
          <div class="field mt-2">
            <label>Última mensagem</label>
            <span>{{ formatDateTime(settings.last_message_at) }}</span>
          </div>
          <div class="field mt-2">
            <label>Ativos assinados</label>
            <span>{{ settings.active_sources }}</span>
          </div>
          <div class="field mt-2">
            <label>Worker</label>
            <span>{{ settings.worker_running ? 'Rodando no backend' : 'Parado' }}</span>
          </div>
          <div v-if="settings.last_error" class="alert error mt-2">
            {{ settings.last_error }}
          </div>
          <div class="field mt-4">
            <label>Tópicos assinados</label>
            <div class="flex gap-2 flex-wrap">
              <span v-for="topic in subscribedTopics" :key="topic" class="badge neutral">
                {{ topic }}
              </span>
              <EmptyState v-if="subscribedTopics.length === 0" message="Nenhum tópico ainda." />
            </div>
          </div>
          <p class="muted mt-4" style="font-size: 0.78rem">
            O frontend nunca recebe a senha. A senha fica criptografada no banco e é usada apenas
            pela thread de conexão do backend.
          </p>
        </aside>
      </div>
    </template>
  </div>
</template>
