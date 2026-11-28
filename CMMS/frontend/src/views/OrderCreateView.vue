<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Select from 'primevue/select'
import Textarea from 'primevue/textarea'
import { useToast } from 'primevue/usetoast'

import { errorMessage } from '@/api/client'
import { searchAssets } from '@/api/inventory'
import { createOrder } from '@/api/orders'
import AutocompleteField, { type AutocompleteOption } from '@/components/AutocompleteField.vue'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const toast = useToast()
const auth = useAuthStore()

const form = reactive({
  asset: null as string | null,
  title: '',
  description: '',
  priority: 'media',
  due_date: '',
})

const errors = reactive<Record<string, string>>({})
const submitting = ref(false)
const submitError = ref('')

const priorityOptions = [
  { label: 'Baixa', value: 'baixa' },
  { label: 'Média', value: 'media' },
  { label: 'Alta', value: 'alta' },
  { label: 'Crítica', value: 'critica' },
]

async function fetchAssetOptions(term: string): Promise<AutocompleteOption[]> {
  const results = await searchAssets(term)
  return results.map((asset) => ({ id: asset.id, label: asset.label, hint: asset.path_names }))
}

function validate(): boolean {
  Object.keys(errors).forEach((key) => delete errors[key])
  if (!form.asset) errors.asset = 'Selecione o ativo que precisa de manutenção.'
  if (!form.title.trim()) errors.title = 'Informe o assunto da solicitação.'
  if (!form.description.trim()) errors.description = 'Descreva o problema observado.'
  return Object.keys(errors).length === 0
}

async function submit() {
  submitError.value = ''
  if (!validate()) return

  submitting.value = true
  try {
    const order = await createOrder({
      asset: form.asset as string,
      title: form.title.trim(),
      description: form.description.trim(),
      priority: form.priority,
      due_date: form.due_date || null,
    })
    toast.add({
      severity: 'success',
      summary: 'Solicitação criada',
      detail: `Ordem ${order.number} registrada com sucesso.`,
      life: 3000,
    })
    void router.push({ name: 'order-detail', params: { id: order.id } })
  } catch (error) {
    submitError.value = errorMessage(error, 'Não foi possível criar a solicitação.')
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="stack">
    <div class="page-header">
      <div>
        <h1>Nova solicitação de manutenção</h1>
        <p>Descreva o problema; o analista avalia e abre a ordem com prazo.</p>
      </div>
      <RouterLink :to="{ name: 'dashboard' }">
        <Button label="Voltar" icon="pi pi-arrow-left" text severity="secondary" />
      </RouterLink>
    </div>

    <Message v-if="submitError" severity="error" :closable="false">{{ submitError }}</Message>

    <form class="card stack" @submit.prevent="submit">
      <div class="field">
        <label for="asset">Ativo</label>
        <AutocompleteField
          input-id="asset"
          :model-value="form.asset"
          :search="fetchAssetOptions"
          placeholder="Buscar ativo por nome ou patrimônio"
          @update:model-value="form.asset = $event"
        />
        <small v-if="errors.asset" class="badge badge--danger">{{ errors.asset }}</small>
      </div>

      <div class="field">
        <label for="title">Assunto</label>
        <InputText id="title" v-model="form.title" maxlength="160" placeholder="Resumo do problema" />
        <small v-if="errors.title" class="badge badge--danger">{{ errors.title }}</small>
      </div>

      <div class="field">
        <label for="description">Descrição</label>
        <Textarea
          id="description"
          v-model="form.description"
          rows="4"
          auto-resize
          placeholder="O que está acontecendo com o equipamento?"
        />
        <small v-if="errors.description" class="badge badge--danger">{{ errors.description }}</small>
      </div>

      <div class="grid grid--2">
        <div class="field">
          <label for="priority">Prioridade percebida</label>
          <Select
            input-id="priority"
            v-model="form.priority"
            :options="priorityOptions"
            option-label="label"
            option-value="value"
          />
        </div>

        <div v-if="auth.can('orders.assign')" class="field">
          <label for="due">Prazo (opcional)</label>
          <InputText id="due" v-model="form.due_date" type="date" />
          <small class="muted small">
            Com prazo, a ordem já é criada como aberta. Sem prazo, fica como solicitada.
          </small>
        </div>
      </div>

      <div class="actions">
        <Button type="submit" label="Registrar solicitação" icon="pi pi-check" :loading="submitting" />
        <RouterLink :to="{ name: 'dashboard' }">
          <Button label="Cancelar" text severity="secondary" type="button" />
        </RouterLink>
      </div>
    </form>
  </div>
</template>
