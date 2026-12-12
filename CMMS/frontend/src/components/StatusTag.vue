<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ status: string }>()

const mapping: Record<string, { label: string; css: string }> = {
  solicitada: { label: 'Solicitada', css: 'info' },
  aberta: { label: 'Aberta', css: 'neutral' },
  em_execucao: { label: 'Em execução', css: 'soon' },
  encerrada: { label: 'Encerrada', css: 'ontime' },
  cancelada: { label: 'Cancelada', css: 'overdue' },
}

const entry = computed(
  () => mapping[props.status] ?? { label: props.status, css: 'neutral' },
)
</script>

<template>
  <span class="badge" :class="entry.css">{{ entry.label }}</span>
</template>
