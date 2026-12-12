<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import Button from 'primevue/button'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import InputText from 'primevue/inputtext'
import { useConfirm } from 'primevue/useconfirm'

import AssetMqttDialog from '@/components/AssetMqttDialog.vue'
import DueBadge from '@/components/DueBadge.vue'
import EmptyState from '@/components/EmptyState.vue'
import InventoryFormDialog from '@/components/InventoryFormDialog.vue'
import InventoryTreeNode from '@/components/InventoryTreeNode.vue'
import MoveAssetDialog from '@/components/MoveAssetDialog.vue'
import PageHeader from '@/components/PageHeader.vue'
import StatusTag from '@/components/StatusTag.vue'
import {
  archiveNode,
  createNode,
  fetchNodeOrders,
  fetchTree,
  updateNode,
} from '@/api/inventory'
import type { NodePayload } from '@/api/inventory'
import { apiErrorMessage } from '@/api/http'
import type {
  InventoryTreeNode as TreeNode,
  NodeKind,
  Order,
  TelemetrySource,
} from '@/api/types'
import {
  createTelemetrySource,
  listSourcesForAsset,
  updateTelemetrySource,
} from '@/api/telemetry'
import { useAuthStore } from '@/stores/auth'
import { useNotificationsStore } from '@/stores/notifications'

const auth = useAuthStore()
const router = useRouter()
const confirm = useConfirm()
const notifications = useNotificationsStore()

const tree = ref<TreeNode[]>([])
const search = ref('')
const loading = ref(true)
const selected = ref<TreeNode | null>(null)
const selectedOrders = ref<Order[]>([])
const selectedMessage = ref('')
const ordersLoading = ref(false)
const canManage = computed(() => auth.can('inventory.manage'))

const formVisible = ref(false)
const formKind = ref<NodeKind>('plant_unit')
const formNode = ref<TreeNode | null>(null)
const formContext = ref<Record<string, string | undefined>>({})
const formError = ref('')
const saving = ref(false)

const moveVisible = ref(false)
const movingAsset = ref<TreeNode | null>(null)
const moveError = ref('')

const mqttVisible = ref(false)
const mqttAsset = ref<TreeNode | null>(null)
const mqttSource = ref<TelemetrySource | null>(null)
const mqttError = ref('')
const mqttSaving = ref(false)

interface NodeContext {
  plantUnitId?: string
  departmentId?: string
  lineId?: string
  parentId?: string
}

const contexts = ref<Map<string, NodeContext>>(new Map())

const childKinds: Record<string, NodeKind | null> = {
  plant_unit: 'department',
  department: 'line',
  line: 'asset',
  asset: 'asset',
}

function buildContexts(nodes: TreeNode[], parent: NodeContext = {}, map = new Map()): Map<string, NodeContext> {
  for (const node of nodes) {
    const context: NodeContext = { ...parent }
    if (node.kind === 'plant_unit') context.plantUnitId = node.id
    if (node.kind === 'department') context.departmentId = node.id
    if (node.kind === 'line') context.lineId = node.id
    if (node.kind === 'asset') {
      context.parentId = parent.parentId
      map.set(node.id, { ...context })
      const childContext = { ...context, parentId: node.id }
      buildContexts(node.children ?? [], childContext, map)
      continue
    }
    map.set(node.id, context)
    const children =
      node.kind === 'plant_unit'
        ? (node.departments ?? [])
        : node.kind === 'department'
          ? (node.lines ?? [])
          : (node.assets ?? [])
    buildContexts(children, context, map)
  }
  return map
}

function matches(node: TreeNode, term: string): boolean {
  const haystack = `${node.name} ${node.code}`.toLowerCase()
  return haystack.includes(term.toLowerCase())
}

function filterNodes(nodes: TreeNode[], term: string): TreeNode[] {
  if (!term) return nodes
  const result: TreeNode[] = []
  for (const node of nodes) {
    const copy = { ...node }
    let children: TreeNode[] = []
    if (node.kind === 'plant_unit') {
      children = filterNodes(node.departments ?? [], term)
      copy.departments = children
    } else if (node.kind === 'department') {
      children = filterNodes(node.lines ?? [], term)
      copy.lines = children
    } else if (node.kind === 'line') {
      children = filterNodes(node.assets ?? [], term)
      copy.assets = children
    } else {
      children = filterNodes(node.children ?? [], term)
      copy.children = children
    }
    if (matches(node, term) || children.length > 0) result.push(copy)
  }
  return result
}

const filteredTree = computed(() => filterNodes(tree.value, search.value.trim()))

function findNode(nodes: TreeNode[], id: string): TreeNode | null {
  for (const node of nodes) {
    if (node.id === id) return node
    const children =
      node.kind === 'plant_unit'
        ? (node.departments ?? [])
        : node.kind === 'department'
          ? (node.lines ?? [])
          : node.kind === 'line'
            ? (node.assets ?? [])
            : (node.children ?? [])
    const found = findNode(children, id)
    if (found) return found
  }
  return null
}

async function loadTree(selectId?: string): Promise<void> {
  loading.value = true
  try {
    tree.value = await fetchTree()
    contexts.value = buildContexts(tree.value) as Map<string, NodeContext>
    if (selectId) {
      const node = findNode(tree.value, selectId)
      if (node) await selectNode(node)
    } else if (!selected.value && tree.value.length > 0) {
      const first = tree.value[0]
      selected.value = first
      await loadOrders(first)
    } else if (selected.value) {
      const current = findNode(tree.value, selected.value.id)
      if (current) selected.value = current
    }
  } catch (error) {
    notifications.error('Falha ao carregar inventário', apiErrorMessage(error))
  } finally {
    loading.value = false
  }
}

async function loadOrders(node: TreeNode): Promise<void> {
  ordersLoading.value = true
  try {
    const data = await fetchNodeOrders(node.kind, node.id)
    selectedOrders.value = data.orders
    selectedMessage.value = data.empty
      ? data.empty_message ||
        'Nenhuma ordem de manutenção vinculada a este nó do inventário.'
      : ''
  } catch (error) {
    selectedOrders.value = []
    selectedMessage.value = 'Não foi possível carregar as ordens deste nó.'
    notifications.error('Falha ao carregar ordens', apiErrorMessage(error))
  } finally {
    ordersLoading.value = false
  }
}

async function selectNode(node: TreeNode): Promise<void> {
  selected.value = node
  await loadOrders(node)
}

function openAdd(node: TreeNode): void {
  const kind = childKinds[node.kind]
  if (node.kind === 'asset' && (node.depth ?? 1) >= 5) {
    notifications.warning('Limite de níveis', 'Um ativo pode ter no máximo cinco níveis.')
    return
  }
  if (!kind) {
    notifications.warning('Limite de níveis', 'Um ativo pode ter no máximo cinco níveis.')
    return
  }
  const context = contexts.value.get(node.id) ?? {}
  formKind.value = kind
  formNode.value = null
  formError.value = ''
  if (node.kind === 'plant_unit') {
    formContext.value = { plantUnitId: node.id }
  } else if (node.kind === 'department') {
    formContext.value = { plantUnitId: context.plantUnitId, departmentId: node.id }
  } else if (node.kind === 'line') {
    formContext.value = { lineId: node.id, plantUnitId: context.plantUnitId }
  } else {
    formContext.value = {
      ...context,
      parentId: node.id,
      lineId: context.lineId,
    }
  }
  formVisible.value = true
}

function openCreateUnit(): void {
  formKind.value = 'plant_unit'
  formNode.value = null
  formContext.value = {}
  formError.value = ''
  formVisible.value = true
}

function openEdit(node: TreeNode): void {
  formKind.value = node.kind
  formNode.value = node
  formContext.value = { ...(contexts.value.get(node.id) ?? {}) }
  formError.value = ''
  formVisible.value = true
}

async function submitForm(payload: Record<string, unknown>): Promise<void> {
  saving.value = true
  formError.value = ''
  try {
    if (formNode.value) {
      await updateNode(formKind.value, formNode.value.id, payload as unknown as NodePayload)
      notifications.success('Nó atualizado', 'As alterações foram salvas.')
      await loadTree(selected.value?.id)
    } else {
      const created = (await createNode(
        formKind.value,
        payload as unknown as NodePayload,
      )) as { id: string }
      notifications.success('Nó cadastrado', 'O inventário foi atualizado.')
      formVisible.value = false
      await loadTree(created.id)
    }
    formVisible.value = false
  } catch (error) {
    formError.value = apiErrorMessage(error)
  } finally {
    saving.value = false
  }
}

function archive(node: TreeNode): void {
  confirm.require({
    message: `Arquivar "${node.name}"? O histórico permanece consultável, mas o nó sai das listas operacionais.`,
    header: 'Arquivar nó do inventário',
    icon: 'pi pi-box',
    acceptLabel: 'Arquivar',
    rejectLabel: 'Cancelar',
    accept: async () => {
      try {
        await archiveNode(node.kind, node.id)
        notifications.success('Nó arquivado', 'O histórico foi preservado.')
        if (selected.value?.id === node.id) {
          selected.value = null
          selectedOrders.value = []
        }
        await loadTree(selected.value?.id)
      } catch (error) {
        notifications.error('Não foi possível arquivar', apiErrorMessage(error))
      }
    },
  })
}

function openMove(node: TreeNode): void {
  if (node.kind !== 'asset') return
  movingAsset.value = node
  moveError.value = ''
  moveVisible.value = true
}

async function submitMove(payload: { parent: string | null; line: string | null }): Promise<void> {
  if (!movingAsset.value) return
  moveError.value = ''
  try {
    const body: Record<string, unknown> = { parent: payload.parent }
    if (!payload.parent) body.line = payload.line
    await updateNode('asset', movingAsset.value.id, body)
    notifications.success('Ativo movido', 'A hierarquia foi recalculada.')
    moveVisible.value = false
    await loadTree(movingAsset.value.id)
  } catch (error) {
    moveError.value = apiErrorMessage(error)
  }
}

async function openMqtt(node: TreeNode): Promise<void> {
  if (node.kind !== 'asset') return
  mqttAsset.value = node
  mqttSource.value = null
  mqttError.value = ''
  mqttVisible.value = true
  try {
    const sources = await listSourcesForAsset(node.id)
    mqttSource.value = sources[0] ?? null
  } catch (error) {
    mqttError.value = apiErrorMessage(error)
  }
}

async function saveMqtt(payload: {
  topic: string
  expected_variables: string[]
  inactivity_limit_minutes: number
  description: string
  is_active: boolean
}): Promise<void> {
  if (!mqttAsset.value) return
  if (!payload.topic) {
    mqttError.value = 'Informe o tópico MQTT.'
    return
  }
  mqttSaving.value = true
  mqttError.value = ''
  try {
    const body = { ...payload, asset: mqttAsset.value.id }
    if (mqttSource.value) {
      await updateTelemetrySource(mqttSource.value.id, body)
    } else {
      await createTelemetrySource(body)
    }
    mqttVisible.value = false
    notifications.success('MQTT configurado', 'O backend já pode assinar este ativo.')
    await loadTree(selected.value?.id)
  } catch (error) {
    mqttError.value = apiErrorMessage(error)
  } finally {
    mqttSaving.value = false
  }
}

function openOrder(order: Order): void {
  void router.push({ name: 'order-detail', params: { id: order.id } })
}

function formatDate(value: string | null): string {
  if (!value) return '—'
  return new Date(`${value}T12:00:00`).toLocaleDateString('pt-BR')
}

onMounted(() => void loadTree())
</script>

<template>
  <div>
    <PageHeader
      title="Inventário"
      subtitle="Navegue da unidade fabril até o ativo e veja as ordens vinculadas a cada nó."
    >
      <template #actions>
        <Button
          v-if="canManage"
          label="Nova unidade fabril"
          icon="pi pi-plus"
          data-test="new-unit"
          @click="openCreateUnit"
        />
        <Button label="Atualizar" icon="pi pi-refresh" outlined @click="loadTree(selected?.id)" />
      </template>
    </PageHeader>

    <div class="tree-panel">
      <section class="card">
        <div class="card-title">
          <h3>Estrutura fabril</h3>
          <span class="hint">{{ tree.length }} unidade(s)</span>
        </div>
        <div class="field">
          <InputText
            v-model="search"
            placeholder="Buscar por nome ou código"
            data-test="tree-search"
          />
        </div>
        <div v-if="loading" class="mt-4 muted">
          <i class="pi pi-spin pi-spinner"></i> Carregando inventário…
        </div>
        <div v-else-if="filteredTree.length === 0" class="mt-4">
          <EmptyState
            :message="search ? 'Nenhum nó corresponde à busca.' : 'Nenhuma unidade fabril cadastrada.'"
            :icon="search ? 'pi pi-search' : 'pi pi-sitemap'"
          />
        </div>
        <div v-else class="tree mt-4" role="tree" data-test="inventory-tree">
          <InventoryTreeNode
            v-for="node in filteredTree"
            :key="node.id"
            :node="node"
            :selected-id="selected?.id ?? null"
            :force-expanded="search.trim().length > 0"
            :can-manage="canManage"
            @select="selectNode"
            @add="openAdd"
            @edit="openEdit"
            @archive="archive"
            @move="openMove"
            @mqtt="openMqtt"
          />
        </div>
      </section>

      <section class="card">
        <div class="card-title">
          <h3>
            {{ selected ? `Ordens de ${selected.name}` : 'Ordens do nó selecionado' }}
          </h3>
          <span v-if="selected" class="badge neutral">{{ selectedOrders.length }} ordem(ns)</span>
        </div>
        <p v-if="selected" class="muted" style="margin-top: 0">
          {{ selected.kind === 'asset' ? 'Ordens do ativo e de seus subativos.' : 'Ordens agregadas dos descendentes deste nó, com a origem de cada uma.' }}
        </p>
        <div v-if="!selected" class="mt-4">
          <EmptyState
            message="Selecione um nó do inventário."
            hint="As ordens de manutenção aparecem aqui."
            icon="pi pi-hand-pointer"
          />
        </div>
        <div v-else-if="ordersLoading" class="mt-4 muted">
          <i class="pi pi-spin pi-spinner"></i> Carregando ordens…
        </div>
        <div v-else class="table-wrap mt-2">
          <DataTable
            :value="selectedOrders"
            data-key="id"
            size="small"
            responsive-layout="scroll"
            :loading="ordersLoading"
            @row-click="(event: any) => openOrder(event.data)"
          >
            <Column field="number" header="OM" style="width: 85px">
              <template #body="{ data: row }"><strong>#{{ row.number }}</strong></template>
            </Column>
            <Column header="Ativo">
              <template #body="{ data: row }">{{ row.asset_detail?.name }}</template>
            </Column>
            <Column header="Situação" style="width: 120px">
              <template #body="{ data: row }"><StatusTag :status="row.status" /></template>
            </Column>
            <Column header="Prazo" style="width: 200px">
              <template #body="{ data: row }">
                <div class="flex gap-2 align-center flex-wrap">
                  <span>{{ formatDate(row.due_date) }}</span>
                  <DueBadge v-if="['solicitada', 'aberta', 'em_execucao'].includes(row.status)" :state="row.due_state" />
                </div>
              </template>
            </Column>
            <Column header="Responsável">
              <template #body="{ data: row }">{{ row.assignee_display }}</template>
            </Column>
            <Column header="Origem" class="hide-mobile">
              <template #body="{ data: row }">
                <small class="muted">{{ row.origin ?? row.asset_detail?.name }}</small>
              </template>
            </Column>
            <template #empty>
              <EmptyState :message="selectedMessage || 'Nenhuma ordem vinculada a este nó.'" />
            </template>
          </DataTable>
        </div>
      </section>
    </div>

    <InventoryFormDialog
      v-model:visible="formVisible"
      :kind="formKind"
      :node="formNode"
      :context="formContext"
      :saving="saving"
      :error="formError"
      @submit="submitForm"
    />
    <AssetMqttDialog
      v-model:visible="mqttVisible"
      :asset="mqttAsset ? { id: mqttAsset.id, name: mqttAsset.name, code: mqttAsset.code } : null"
      :source="mqttSource"
      :saving="mqttSaving"
      :error="mqttError"
      @save="saveMqtt"
    />
    <MoveAssetDialog
      v-model:visible="moveVisible"
      :asset="movingAsset"
      :saving="saving"
      :error="moveError"
      @submit="submitMove"
    />
  </div>
</template>
