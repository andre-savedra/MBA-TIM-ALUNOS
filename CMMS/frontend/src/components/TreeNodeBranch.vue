<script setup lang="ts">
import { computed } from 'vue'

import type { TreeNode } from '@/types/models'

interface TreeNodeLike extends TreeNode {
  departments?: TreeNodeLike[]
  lines?: TreeNodeLike[]
  assets?: TreeNodeLike[]
  children?: TreeNodeLike[]
}

defineOptions({ name: 'TreeNodeBranch' })

const props = defineProps<{
  node: TreeNodeLike
  expanded: Set<string>
  selectedId: string | null
}>()

const emit = defineEmits<{
  (event: 'toggle', id: string): void
  (event: 'select', node: TreeNodeLike): void
}>()

const children = computed<TreeNodeLike[]>(
  () => props.node.departments ?? props.node.lines ?? props.node.assets ?? props.node.children ?? [],
)

const isOpen = computed(() => props.expanded.has(props.node.id))
const hasChildren = computed(() => children.value.length > 0)

const icons: Record<string, string> = {
  plant_unit: 'pi-building',
  department: 'pi-box',
  line: 'pi-sitemap',
  asset: 'pi-cog',
}

const statusClass: Record<string, string> = {
  operando: 'badge--success',
  parado: 'badge--danger',
  em_manutencao: 'badge--warning',
}
</script>

<template>
  <div class="tree-node">
    <div
      class="tree-node__row"
      :class="{ 'is-selected': selectedId === node.id, 'is-asset': node.type === 'asset' }"
    >
      <button
        v-if="hasChildren"
        type="button"
        class="tree-node__toggle"
        :aria-label="isOpen ? 'Recolher' : 'Expandir'"
        @click="emit('toggle', node.id)"
      >
        <i :class="isOpen ? 'pi pi-chevron-down' : 'pi pi-chevron-right'" />
      </button>
      <span v-else class="tree-node__spacer" />

      <button type="button" class="tree-node__label" @click="emit('select', node)">
        <i :class="`pi ${icons[node.type] ?? 'pi-circle'}`" />
        <span>{{ node.name }}</span>
        <small class="muted">{{ node.code }}</small>
        <span v-if="node.type === 'asset' && node.status" class="badge" :class="statusClass[node.status]">
          {{ node.status }}
        </span>
      </button>
    </div>

    <div v-if="isOpen && hasChildren" class="tree-node__children">
      <TreeNodeBranch
        v-for="child in children"
        :key="child.id"
        :node="child"
        :expanded="expanded"
        :selected-id="selectedId"
        @toggle="emit('toggle', $event)"
        @select="emit('select', $event)"
      />
    </div>
  </div>
</template>
