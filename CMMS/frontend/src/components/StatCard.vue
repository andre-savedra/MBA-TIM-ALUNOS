<script setup lang="ts">
withDefaults(
  defineProps<{
    label: string
    value: number | string
    icon?: string
    tone?: 'primary' | 'warning' | 'danger' | 'success'
  }>(),
  { icon: 'pi pi-chart-bar', tone: 'primary' },
)
</script>

<template>
  <div class="stat-card">
    <div class="stat-icon" :class="tone">
      <i :class="icon"></i>
    </div>
    <div>
      <div class="stat-value">{{ value }}</div>
      <div class="stat-label">{{ label }}</div>
    </div>
  </div>
</template>
