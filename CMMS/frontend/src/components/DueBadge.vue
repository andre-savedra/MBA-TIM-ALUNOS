<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ state: string; days?: number }>()

const entry = computed(() => {
  if (props.state === 'atrasada') {
    return { label: 'Atrasada', css: 'overdue', icon: 'pi pi-exclamation-circle' }
  }
  if (props.state === 'vencendo') {
    return { label: 'Vencendo em até 5 dias', css: 'soon', icon: 'pi pi-clock' }
  }
  return { label: 'No prazo', css: 'ontime', icon: 'pi pi-check-circle' }
})
</script>

<template>
  <span class="badge" :class="entry.css">
    <i :class="entry.icon"></i>
    {{ entry.label }}
  </span>
</template>
