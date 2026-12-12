<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import type { InventoryTreeNode } from '@/api/types'

defineOptions({ name: 'InventoryTreeNode' })

const props = withDefaults(
  defineProps<{
    node: InventoryTreeNode
    selectedId?: string | null
    forceExpanded?: boolean
    level?: number
    canManage?: boolean
  }>(),
  { selectedId: null, forceExpanded: false, level: 0, canManage: false },
)

const emit = defineEmits<{
  select: [node: InventoryTreeNode]
  add: [node: InventoryTreeNode]
  edit: [node: InventoryTreeNode]
  archive: [node: InventoryTreeNode]
  move: [node: InventoryTreeNode]
  mqtt: [node: InventoryTreeNode]
}>()

const expanded = ref(props.forceExpanded || props.level < 1)

const children = computed<InventoryTreeNode[]>(() => {
  if (props.node.kind === 'plant_unit') return props.node.departments ?? []
  if (props.node.kind === 'department') return props.node.lines ?? []
  if (props.node.kind === 'line') return props.node.assets ?? []
  return props.node.children ?? []
})

const childLabel = computed(() => {
  if (props.node.kind === 'plant_unit') return 'Departamento'
  if (props.node.kind === 'department') return 'Linha'
  if (props.node.kind === 'line') return 'Ativo'
  return props.node.depth && props.node.depth >= 5 ? '' : 'Subativo'
})

const icon = computed(() => {
  const icons: Record<string, string> = {
    plant_unit: 'pi pi-building',
    department: 'pi pi-th-large',
    line: 'pi pi-sliders-h',
    asset: 'pi pi-cog',
  }
  return icons[props.node.kind] ?? 'pi pi-circle'
})

watch(
  () => props.forceExpanded,
  (value) => {
    if (value) expanded.value = true
  },
)

function toggle(): void {
  if (children.value.length > 0) expanded.value = !expanded.value
}

function selectNode(): void {
  emit('select', props.node)
}

function addChild(event: MouseEvent): void {
  event.stopPropagation()
  emit('add', props.node)
}

function editNode(event: MouseEvent): void {
  event.stopPropagation()
  emit('edit', props.node)
}

function archiveNode(event: MouseEvent): void {
  event.stopPropagation()
  emit('archive', props.node)
}

function moveNode(event: MouseEvent): void {
  event.stopPropagation()
  emit('move', props.node)
}

function mqttNode(event: MouseEvent): void {
  event.stopPropagation()
  emit('mqtt', props.node)
}
</script>

<template>
  <div class="tree-node">
    <div
      class="tree-row"
      :class="{ selected: selectedId === node.id }"
      role="treeitem"
      :aria-expanded="expanded"
      tabindex="0"
      @click="selectNode"
      @keydown.enter="selectNode"
    >
      <i
        v-if="children.length > 0"
        class="pi"
        :class="expanded ? 'pi-chevron-down' : 'pi-chevron-right'"
        style="font-size: 0.65rem; width: 12px"
        @click.stop="toggle"
      ></i>
      <span v-else style="width: 12px"></span>
      <i class="kind-icon" :class="icon"></i>
      <span class="node-name">{{ node.name }}</span>
      <span class="badge neutral" style="font-size: 0.65rem">{{ node.code }}</span>
      <span
        v-if="node.kind === 'asset' && node.operational_status"
        class="dot"
        :class="{ off: node.operational_status !== 'operando' }"
        :title="node.operational_status"
      ></span>
      <span v-if="canManage" class="node-actions">
        <button
          v-if="childLabel"
          type="button"
          class="p-button p-button-text p-button-rounded p-button-sm"
          :title="`Adicionar ${childLabel.toLowerCase()}`"
          @click="addChild"
        >
          <i class="pi pi-plus"></i>
        </button>
        <button
          type="button"
          class="p-button p-button-text p-button-rounded p-button-sm"
          title="Editar"
          @click="editNode"
        >
          <i class="pi pi-pencil"></i>
        </button>
        <button
          v-if="node.kind === 'asset'"
          type="button"
          class="p-button p-button-text p-button-rounded p-button-sm"
          title="Configurar MQTT"
          @click="mqttNode"
        >
          <i class="pi pi-wifi"></i>
        </button>
        <button
          v-if="node.kind === 'asset'"
          type="button"
          class="p-button p-button-text p-button-rounded p-button-sm"
          title="Mover ativo"
          @click="moveNode"
        >
          <i class="pi pi-arrows-alt"></i>
        </button>
        <button
          type="button"
          class="p-button p-button-text p-button-rounded p-button-sm"
          title="Arquivar"
          @click="archiveNode"
        >
          <i class="pi pi-box"></i>
        </button>
      </span>
    </div>
    <div v-if="expanded && children.length > 0" class="tree-children" role="group">
      <InventoryTreeNode
        v-for="child in children"
        :key="child.id"
        :node="child"
        :selected-id="selectedId"
        :force-expanded="forceExpanded"
        :level="level + 1"
        :can-manage="canManage"
        @select="emit('select', $event)"
        @add="emit('add', $event)"
        @edit="emit('edit', $event)"
        @archive="emit('archive', $event)"
        @move="emit('move', $event)"
        @mqtt="emit('mqtt', $event)"
      />
    </div>
  </div>
</template>
