<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import Button from 'primevue/button'
import Select from 'primevue/select'
import Textarea from 'primevue/textarea'

import AutocompleteInput from '@/components/AutocompleteInput.vue'
import PageHeader from '@/components/PageHeader.vue'
import { autocompleteAssets } from '@/api/inventory'
import { createOrder } from '@/api/orders'
import { apiErrorMessage } from '@/api/http'
import type { AutocompleteItem } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { useNotificationsStore } from '@/stores/notifications'

const router = useRouter()
const auth = useAuthStore()
const notifications = useNotificationsStore()

const asset = ref<AutocompleteItem | null>(null)
const description = ref('')
const priority = ref('media')
const dueDate = ref('')
const openImmediately = ref(false)
const saving = ref(false)
const errors = ref<Record<string, string>>({})

const priorityOptions = [
  { label: 'Baixa', value: 'baixa' },
  { label: 'Média', value: 'media' },
  { label: 'Alta', value: 'alta' },
  { label: 'Crítica', value: 'critica' },
]

const canOpenDirectly = computed(() => auth.can('orders.manage'))

function validate(): boolean {
  const next: Record<string, string> = {}
  if (!asset.value) next.asset = 'Selecione o ativo afetado.'
  if (!description.value.trim()) next.description = 'Descreva o problema observado.'
  if (openImmediately.value && !dueDate.value) next.dueDate = 'Informe o prazo da ordem.'
  errors.value = next
  return Object.keys(next).length === 0
}

async function submit(): Promise<void> {
  if (!validate() || !asset.value) return
  saving.value = true
  try {
    const order = await createOrder({
      asset: asset.value.id,
      description: description.value.trim(),
      priority: priority.value,
      due_date: dueDate.value || null,
      status: openImmediately.value ? 'aberta' : 'solicitada',
    })
    notifications.success(
      openImmediately.value ? 'Ordem aberta' : 'Solicitação registrada',
      `OM-${order.number} criada com sucesso.`,
    )
    await router.push({ name: 'order-detail', params: { id: order.id } })
  } catch (error) {
    notifications.error('Não foi possível criar', apiErrorMessage(error))
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div>
    <PageHeader
      title="Nova solicitação de manutenção"
      subtitle="Descreva o problema e o ativo afetado. A equipe de manutenção dará seguimento."
    >
      <template #actions>
        <Button label="Voltar" icon="pi pi-arrow-left" text @click="router.back()" />
      </template>
    </PageHeader>

    <section class="card" style="max-width: 860px">
      <form class="dialog-form" @submit.prevent="submit">
        <div class="field">
          <label for="asset">Ativo afetado *</label>
          <AutocompleteInput
            id="asset"
            v-model="asset"
            :search="autocompleteAssets"
            placeholder="Busque pelo nome ou patrimônio (mín. 3 letras)"
            input-id="asset"
          />
          <small v-if="errors.asset" class="text-danger">{{ errors.asset }}</small>
        </div>
        <div class="field">
          <label for="description">Descrição do problema *</label>
          <Textarea
            id="description"
            v-model="description"
            rows="5"
            auto-resize
            placeholder="O que está acontecendo com o equipamento?"
          />
          <small v-if="errors.description" class="text-danger">{{ errors.description }}</small>
        </div>
        <div class="filters-grid" style="grid-template-columns: repeat(2, minmax(0, 1fr))">
          <div class="field">
            <label for="priority">Prioridade</label>
            <Select
              id="priority"
              v-model="priority"
              :options="priorityOptions"
              option-label="label"
              option-value="value"
            />
          </div>
          <div class="field">
            <label for="due-date">Prazo desejado</label>
            <input id="due-date" v-model="dueDate" type="date" class="p-inputtext" />
            <small v-if="errors.dueDate" class="text-danger">{{ errors.dueDate }}</small>
          </div>
        </div>
        <div v-if="canOpenDirectly" class="field">
          <label class="flex align-center gap-2">
            <input v-model="openImmediately" type="checkbox" />
            Abrir a ordem imediatamente (situação “aberta”)
          </label>
          <small class="muted">
            Ao abrir diretamente, o prazo é obrigatório e a ordem já entra na fila de trabalho.
          </small>
        </div>
        <div class="flex gap-2">
          <Button
            type="submit"
            :label="openImmediately ? 'Abrir ordem' : 'Registrar solicitação'"
            icon="pi pi-send"
            :loading="saving"
          />
          <Button label="Cancelar" text @click="router.back()" />
        </div>
      </form>
    </section>
  </div>
</template>
