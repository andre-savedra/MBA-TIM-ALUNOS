<script setup lang="ts">
import { reactive, watch } from 'vue'
import Button from 'primevue/button'
import Dialog from 'primevue/dialog'
import InputNumber from 'primevue/inputnumber'
import InputText from 'primevue/inputtext'
import Textarea from 'primevue/textarea'
import ToggleSwitch from 'primevue/toggleswitch'

import type { TelemetrySource } from '@/api/types'

const props = defineProps<{
  visible: boolean
  asset: { id: string; name: string; code: string } | null
  source: TelemetrySource | null
  saving?: boolean
  error?: string
}>()

const emit = defineEmits<{
  'update:visible': [value: boolean]
  save: [
    payload: {
      topic: string
      expected_variables: string[]
      inactivity_limit_minutes: number
      description: string
      is_active: boolean
    },
  ]
}>()

const form = reactive({
  topic: '',
  variables: '',
  inactivity: 30,
  description: '',
  isActive: true,
})

watch(
  () => [props.visible, props.source, props.asset],
  () => {
    if (!props.visible) return
    form.topic = props.source?.topic ?? ''
    form.variables = (props.source?.expected_variables ?? []).join(', ')
    form.inactivity = props.source?.inactivity_limit_minutes ?? 30
    form.description = props.source?.description ?? ''
    form.isActive = props.source?.is_active ?? true
  },
  { immediate: true },
)

function close(): void {
  emit('update:visible', false)
}

function submit(): void {
  emit('save', {
    topic: form.topic.trim(),
    expected_variables: form.variables
      .split(',')
      .map((item) => item.trim())
      .filter(Boolean),
    inactivity_limit_minutes: form.inactivity,
    description: form.description.trim(),
    is_active: form.isActive,
  })
}
</script>

<template>
  <Dialog
    :visible="visible"
    :header="source ? 'Configurar MQTT do ativo' : 'Ativar MQTT no ativo'"
    modal
    :style="{ width: '560px' }"
    @update:visible="emit('update:visible', $event)"
  >
    <form class="dialog-form" @submit.prevent="submit">
      <div v-if="asset" class="alert info">
        Ativo <strong>{{ asset.name }}</strong> ({{ asset.code }}). O backend assina o tópico e
        grava todas as mensagens recebidas, mesmo com o navegador fechado.
      </div>
      <div class="field">
        <label for="mqtt-topic">Tópico MQTT *</label>
        <InputText
          id="mqtt-topic"
          v-model="form.topic"
          placeholder="senai/linha-cnc/torno-01"
        />
        <small class="muted">
          Aceita curingas MQTT na assinatura do broker. O payload recebido é salvo em JSON.
        </small>
      </div>
      <div class="field">
        <label for="mqtt-variables">Variáveis esperadas</label>
        <InputText
          id="mqtt-variables"
          v-model="form.variables"
          placeholder="temperatura, vibracao, motor.rpm"
        />
        <small class="muted">
          Separe por vírgula. Campos extras do JSON continuam disponíveis mesmo que não estejam
          listados aqui.
        </small>
      </div>
      <div class="filters-grid" style="grid-template-columns: 1fr 1fr">
        <div class="field">
          <label for="mqtt-inactivity">Inatividade (min)</label>
          <InputNumber
            id="mqtt-inactivity"
            v-model="form.inactivity"
            :min="1"
            :max="10080"
            show-buttons
          />
        </div>
        <div class="field">
          <label class="flex align-center gap-2">
            <ToggleSwitch v-model="form.isActive" />
            Fonte ativa
          </label>
          <small class="muted">Fontes inativas não são assinadas.</small>
        </div>
      </div>
      <div class="field">
        <label for="mqtt-description">Descrição</label>
        <Textarea
          id="mqtt-description"
          v-model="form.description"
          rows="2"
          placeholder="Gateway, localização ou observações"
        />
      </div>
      <div v-if="error" class="alert error">{{ error }}</div>
      <div class="flex gap-2">
        <Button type="submit" label="Salvar configuração" icon="pi pi-check" :loading="saving" />
        <Button label="Cancelar" text type="button" @click="close" />
      </div>
    </form>
  </Dialog>
</template>
