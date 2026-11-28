<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ status?: string | null; label?: string }>()

const statusMap: Record<string, { label: string; css: string }> = {
  solicitada: { label: 'Solicitada', css: 'badge--info' },
  aberta: { label: 'Aberta', css: 'badge--info' },
  em_execucao: { label: 'Em execução', css: 'badge--warning' },
  encerrada: { label: 'Encerrada', css: 'badge--success' },
  cancelada: { label: 'Cancelada', css: '' },
}

const meta = computed(() => statusMap[props.status ?? ''] ?? { label: props.status ?? '', css: '' })
const text = computed(() => props.label ?? meta.value.label)
</script>

<template>
  <span class="badge" :class="meta.css">{{ text }}</span>
</template>
