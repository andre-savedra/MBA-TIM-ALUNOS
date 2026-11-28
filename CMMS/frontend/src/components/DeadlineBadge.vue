<script setup lang="ts">
import { computed } from 'vue'

import type { DeadlineState } from '@/types/models'

const props = defineProps<{ state: DeadlineState | string }>()

const map: Record<string, { label: string; css: string }> = {
  atrasada: { label: 'Atrasada', css: 'badge--danger' },
  vencendo: { label: 'Vence em até 5 dias', css: 'badge--warning' },
  no_prazo: { label: 'No prazo', css: 'badge--success' },
  sem_prazo: { label: 'Sem prazo', css: '' },
  fechada: { label: 'Fechada', css: '' },
}

const meta = computed(() => map[props.state] ?? { label: props.state, css: '' })
</script>

<template>
  <span class="badge" :class="meta.css" :title="meta.label">{{ meta.label }}</span>
</template>
