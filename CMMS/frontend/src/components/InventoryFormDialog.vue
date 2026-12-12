<script setup lang="ts">
import { computed, reactive, watch } from 'vue'
import Button from 'primevue/button'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Select from 'primevue/select'

import type { InventoryTreeNode, NodeKind } from '@/api/types'

const props = defineProps<{
  visible: boolean
  kind: NodeKind
  node: InventoryTreeNode | null
  context: { plantUnitId?: string; departmentId?: string; lineId?: string; parentId?: string }
  saving?: boolean
  error?: string
}>()

const emit = defineEmits<{
  'update:visible': [value: boolean]
  submit: [payload: Record<string, unknown>]
}>()

const form = reactive({
  name: '',
  code: '',
  address: '',
  asset_type: 'equipamento',
  operational_status: 'operando',
})

const kindLabels: Record<NodeKind, string> = {
  plant_unit: 'Unidade fabril',
  department: 'Departamento',
  line: 'Linha de produção',
  asset: 'Ativo',
}

const isEdit = computed(() => Boolean(props.node))
const title = computed(
  () => `${isEdit.value ? 'Editar' : 'Novo'} ${kindLabels[props.kind].toLowerCase()}`,
)

const statusOptions = [
  { label: 'Operando', value: 'operando' },
  { label: 'Parado', value: 'parado' },
  { label: 'Em manutenção', value: 'em_manutencao' },
  { label: 'Desativado', value: 'desativado' },
]

watch(
  () => [props.visible, props.node, props.kind],
  () => {
    if (!props.visible) return
    form.name = props.node?.name ?? ''
    form.code = props.node?.code ?? ''
    form.address = ''
    form.asset_type = props.node?.asset_type ?? 'equipamento'
    form.operational_status = props.node?.operational_status ?? 'operando'
  },
  { immediate: true },
)

function close(): void {
  emit('update:visible', false)
}

function submit(): void {
  const payload: Record<string, unknown> = { name: form.name, code: form.code }
  if (props.kind === 'plant_unit') {
    payload.address = form.address
  } else if (props.kind === 'department') {
    payload.plant_unit = props.context.plantUnitId
  } else if (props.kind === 'line') {
    payload.department = props.context.departmentId
  } else if (props.kind === 'asset') {
    payload.asset_type = form.asset_type
    payload.operational_status = form.operational_status
    if (!isEdit.value) {
      if (props.context.parentId) payload.parent = props.context.parentId
      if (props.context.lineId) payload.line = props.context.lineId
    }
  }
  emit('submit', payload)
}
</script>

<template>
  <Dialog
    :visible="visible"
    :header="title"
    modal
    :style="{ width: '520px' }"
    @update:visible="emit('update:visible', $event)"
  >
    <form class="dialog-form" @submit.prevent="submit">
      <div class="field">
        <label for="node-name">Nome *</label>
        <InputText id="node-name" v-model="form.name" />
      </div>
      <div class="field">
        <label for="node-code">{{ kind === 'asset' ? 'Código de patrimônio *' : 'Código *' }}</label>
        <InputText id="node-code" v-model="form.code" />
      </div>
      <div v-if="kind === 'plant_unit'" class="field">
        <label for="node-address">Endereço</label>
        <InputText id="node-address" v-model="form.address" />
      </div>
      <template v-if="kind === 'asset'">
        <div class="filters-grid" style="grid-template-columns: 1fr 1fr">
          <div class="field">
            <label for="asset-type">Tipo</label>
            <InputText id="asset-type" v-model="form.asset_type" />
          </div>
          <div class="field">
            <label for="asset-status">Situação operacional</label>
            <Select
              id="asset-status"
              v-model="form.operational_status"
              :options="statusOptions"
              option-label="label"
              option-value="value"
            />
          </div>
        </div>
      </template>
      <div v-if="error" class="alert error">{{ error }}</div>
      <div class="flex gap-2">
        <Button type="submit" label="Salvar" icon="pi pi-check" :loading="saving" />
        <Button label="Cancelar" text type="button" @click="close" />
      </div>
    </form>
  </Dialog>
</template>
