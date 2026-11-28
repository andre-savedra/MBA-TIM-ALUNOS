<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import Button from 'primevue/button'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Select from 'primevue/select'
import { useToast } from 'primevue/usetoast'

import {
  archiveAsset,
  createAsset,
  createDepartment,
  createLine,
  createPlantUnit,
  fetchAssets,
  fetchDepartments,
  fetchLines,
  fetchNodeOrders,
  fetchPlantUnits,
  fetchTree,
  moveAsset,
} from '@/api/inventory'
import { errorMessage } from '@/api/client'
import OrderTable from '@/components/OrderTable.vue'
import TreeNodeBranch from '@/components/TreeNodeBranch.vue'
import { useAuthStore } from '@/stores/auth'
import type { Asset, Department, Order, PlantUnit, PlantUnitNode, ProductionLine, TreeNode } from '@/types/models'

const auth = useAuthStore()
const toast = useToast()

const tree = ref<PlantUnitNode[]>([])
const expanded = ref<Set<string>>(new Set())
const selected = ref<TreeNode | null>(null)
const orders = ref<Order[]>([])
const ordersLoading = ref(false)
const treeLoading = ref(false)
const canManage = computed(() => auth.can('inventory.manage'))

const showCreate = ref(false)
const createType = ref<'plant_unit' | 'department' | 'line' | 'asset'>('plant_unit')
const saving = ref(false)
const formError = ref('')

const units = ref<PlantUnit[]>([])
const departments = ref<Department[]>([])
const lines = ref<ProductionLine[]>([])
const parentAssets = ref<Asset[]>([])

const form = reactive({
  name: '',
  code: '',
  unit: null as string | null,
  department: null as string | null,
  line: null as string | null,
  parent: null as string | null,
  assetType: '',
  status: 'operando',
})

const showMove = ref(false)
const moveForm = reactive({ line: null as string | null, parent: null as string | null })

async function loadTree() {
  treeLoading.value = true
  try {
    tree.value = await fetchTree()
  } catch (error) {
    toast.add({ severity: 'error', summary: 'Inventário', detail: errorMessage(error), life: 4000 })
  } finally {
    treeLoading.value = false
  }
}

function toggle(id: string) {
  const next = new Set(expanded.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  expanded.value = next
}

async function selectNode(node: TreeNode) {
  selected.value = node
  ordersLoading.value = true
  try {
    const response = await fetchNodeOrders(node.type, node.id)
    orders.value = response.results
  } catch (error) {
    toast.add({ severity: 'error', summary: 'Ordens', detail: errorMessage(error), life: 4000 })
  } finally {
    ordersLoading.value = false
  }
}

async function loadOptions() {
  try {
    const [unitList, departmentList, lineList] = await Promise.all([
      fetchPlantUnits(),
      fetchDepartments(),
      fetchLines(),
    ])
    units.value = unitList.results
    departments.value = departmentList.results
    lines.value = lineList.results
  } catch {
    // silencioso: opções serão carregadas novamente ao abrir o diálogo
  }
}

async function openCreate(type: typeof createType.value) {
  createType.value = type
  formError.value = ''
  form.name = ''
  form.code = ''
  form.assetType = ''
  form.status = 'operando'
  form.parent = null
  form.unit = selected.value?.type === 'plant_unit' ? selected.value.id : null
  form.department = selected.value?.type === 'department' ? selected.value.id : null
  form.line = selected.value?.type === 'line' ? selected.value.id : null
  await loadOptions()
  if (type === 'asset') {
    const lineId = form.line ?? lines.value[0]?.id ?? null
    form.line = lineId
    if (lineId) await loadParentAssets(lineId)
  }
  showCreate.value = true
}

async function loadParentAssets(lineId: string) {
  const response = await fetchAssets({ line: lineId, page_size: 200 })
  parentAssets.value = response.results
}

async function onFormLineChange(lineId: string | null) {
  form.line = lineId
  form.parent = null
  if (lineId) await loadParentAssets(lineId)
  else parentAssets.value = []
}

async function submitCreate() {
  formError.value = ''
  saving.value = true
  try {
    if (createType.value === 'plant_unit') {
      await createPlantUnit({ name: form.name, code: form.code })
    } else if (createType.value === 'department') {
      await createDepartment({
        plant_unit: form.unit as string,
        name: form.name,
        code: form.code,
      })
    } else if (createType.value === 'line') {
      await createLine({
        department: form.department as string,
        name: form.name,
        code: form.code,
      })
    } else {
      await createAsset({
        line: form.line as string,
        parent: form.parent,
        name: form.name,
        code: form.code,
        asset_type: form.assetType,
        status: form.status as 'operando' | 'parado' | 'em_manutencao',
      })
    }
    showCreate.value = false
    await loadTree()
    toast.add({ severity: 'success', summary: 'Cadastro criado', life: 2500 })
  } catch (error) {
    formError.value = errorMessage(error)
  } finally {
    saving.value = false
  }
}

async function onArchive() {
  if (!selected.value || selected.value.type !== 'asset') return
  if (!window.confirm('Arquivar este ativo? Ele sai das listas operacionais.')) return
  try {
    await archiveAsset(selected.value.id)
    selected.value = null
    orders.value = []
    await loadTree()
    toast.add({ severity: 'success', summary: 'Ativo arquivado', life: 2500 })
  } catch (error) {
    toast.add({ severity: 'error', summary: 'Arquivar', detail: errorMessage(error), life: 5000 })
  }
}

async function openMove() {
  if (!selected.value || selected.value.type !== 'asset') return
  moveForm.line = null
  moveForm.parent = null
  await loadOptions()
  showMove.value = true
}

async function submitMove() {
  if (!selected.value) return
  saving.value = true
  formError.value = ''
  try {
    await moveAsset(selected.value.id, {
      parent: moveForm.parent,
      line: moveForm.line ?? undefined,
    })
    showMove.value = false
    await loadTree()
    toast.add({ severity: 'success', summary: 'Ativo movimentado', life: 2500 })
  } catch (error) {
    formError.value = errorMessage(error)
  } finally {
    saving.value = false
  }
}

const selectedLabel = computed(() => selected.value?.name ?? 'Nenhum item selecionado')

onMounted(async () => {
  await loadTree()
  await loadOptions()
})
</script>

<template>
  <div class="stack">
    <div class="page-header">
      <div>
        <h1>Inventário</h1>
        <p>Unidades fabris, departamentos, linhas e ativos com até cinco níveis.</p>
      </div>
      <div v-if="canManage" class="actions">
        <Button label="Unidade" icon="pi pi-building" severity="secondary" outlined @click="openCreate('plant_unit')" />
        <Button label="Departamento" icon="pi pi-box" severity="secondary" outlined @click="openCreate('department')" />
        <Button label="Linha" icon="pi pi-sitemap" severity="secondary" outlined @click="openCreate('line')" />
        <Button label="Ativo" icon="pi pi-cog" @click="openCreate('asset')" />
      </div>
    </div>

    <div class="grid inventory-grid">
      <section class="card">
        <div class="card__title">
          <h2>Estrutura</h2>
          <span class="small muted">{{ tree.length }} unidade(s)</span>
        </div>
        <div v-if="treeLoading" class="muted small">Carregando árvore…</div>
        <div v-else-if="tree.length === 0" class="empty-state">
          Nenhuma unidade fabril cadastrada ainda.
        </div>
        <div v-else class="tree">
          <TreeNodeBranch
            v-for="node in tree"
            :key="node.id"
            :node="node"
            :expanded="expanded"
            :selected-id="selected?.id ?? null"
            @toggle="toggle"
            @select="selectNode"
          />
        </div>
      </section>

      <section class="card">
        <div class="card__title">
          <h2>{{ selectedLabel }}</h2>
          <div v-if="selected" class="row">
            <Button
              v-if="selected.type === 'asset'"
              label="Abrir ativo"
              icon="pi pi-external-link"
              text
              @click="$router.push({ name: 'asset-detail', params: { id: selected.id } })"
            />
            <Button
              v-if="canManage && selected.type === 'asset'"
              label="Mover"
              icon="pi pi-arrows-alt"
              text
              severity="secondary"
              @click="openMove"
            />
            <Button
              v-if="canManage && selected.type === 'asset'"
              label="Arquivar"
              icon="pi pi-inbox"
              text
              severity="danger"
              @click="onArchive"
            />
          </div>
        </div>

        <div v-if="!selected" class="empty-state">
          Selecione um item da árvore para ver as ordens de manutenção vinculadas.
        </div>
        <div v-else>
          <p class="small muted" style="margin-bottom: 0.75rem">
            Ordens do nó e de seus descendentes: {{ orders.length }} nesta página.
          </p>
          <OrderTable :orders="orders" :loading="ordersLoading" @open="(order) => $router.push({ name: 'order-detail', params: { id: order.id } })" />
        </div>
      </section>
    </div>

    <Dialog v-model:visible="showCreate" :header="`Novo ${createType === 'plant_unit' ? 'unidade fabril' : createType}`" :modal="true" :style="{ width: '520px' }">
      <Message v-if="formError" severity="error" :closable="false" style="margin-bottom: 1rem">
        {{ formError }}
      </Message>
      <div class="stack">
        <div v-if="createType === 'department'" class="field">
          <label for="unit">Unidade fabril</label>
          <Select input-id="unit" v-model="form.unit" :options="units" option-label="name" option-value="id" />
        </div>
        <div v-if="createType === 'line'" class="field">
          <label for="department">Departamento</label>
          <Select
            input-id="department"
            v-model="form.department"
            :options="departments"
            option-label="name"
            option-value="id"
          />
        </div>
        <div v-if="createType === 'asset'" class="field">
          <label for="line">Linha de produção</label>
          <Select
            input-id="line"
            v-model="form.line"
            :options="lines"
            option-label="name"
            option-value="id"
            @update:model-value="onFormLineChange"
          />
        </div>
        <div v-if="createType === 'asset'" class="field">
          <label for="parent">Ativo pai (opcional)</label>
          <Select
            input-id="parent"
            v-model="form.parent"
            :options="parentAssets"
            option-label="name"
            option-value="id"
            placeholder="Nenhum (ativo raiz)"
            show-clear
            filter
          />
        </div>
        <div class="field">
          <label for="name">Nome</label>
          <InputText id="name" v-model="form.name" />
        </div>
        <div class="field">
          <label for="code">Código</label>
          <InputText id="code" v-model="form.code" />
        </div>
        <div v-if="createType === 'asset'" class="grid grid--2">
          <div class="field">
            <label for="asset-type">Tipo</label>
            <InputText id="asset-type" v-model="form.assetType" placeholder="Bomba, motor…" />
          </div>
          <div class="field">
            <label for="status">Situação</label>
            <Select
              input-id="status"
              v-model="form.status"
              :options="[
                { label: 'Operando', value: 'operando' },
                { label: 'Parado', value: 'parado' },
                { label: 'Em manutenção', value: 'em_manutencao' },
              ]"
              option-label="label"
              option-value="value"
            />
          </div>
        </div>
        <div class="actions">
          <Button label="Salvar" icon="pi pi-check" :loading="saving" @click="submitCreate" />
          <Button label="Cancelar" text severity="secondary" @click="showCreate = false" />
        </div>
      </div>
    </Dialog>

    <Dialog v-model:visible="showMove" header="Mover ativo" :modal="true" :style="{ width: '480px' }">
      <Message v-if="formError" severity="error" :closable="false" style="margin-bottom: 1rem">
        {{ formError }}
      </Message>
      <div class="stack">
        <div class="field">
          <label for="move-line">Nova linha</label>
          <Select
            input-id="move-line"
            v-model="moveForm.line"
            :options="lines"
            option-label="name"
            option-value="id"
            placeholder="Manter linha atual"
            show-clear
          />
        </div>
        <div class="field">
          <label for="move-parent">Novo ativo pai</label>
          <Select
            input-id="move-parent"
            v-model="moveForm.parent"
            :options="parentAssets"
            option-label="name"
            option-value="id"
            placeholder="Manter no nível atual"
            show-clear
            filter
          />
        </div>
        <div class="actions">
          <Button label="Mover" icon="pi pi-arrows-alt" :loading="saving" @click="submitMove" />
          <Button label="Cancelar" text severity="secondary" @click="showMove = false" />
        </div>
      </div>
    </Dialog>
  </div>
</template>
