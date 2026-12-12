<script setup lang="ts">
withDefaults(
  defineProps<{
    message: string
    icon?: string
    hint?: string
  }>(),
  { icon: 'pi pi-inbox' },
)
</script>

<template>
  <div class="empty-state">
    <i :class="icon"></i>
    <p>{{ message }}</p>
    <small v-if="hint" class="muted">{{ hint }}</small>
  </div>
</template>
