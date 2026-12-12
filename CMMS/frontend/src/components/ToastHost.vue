<script setup lang="ts">
import { watch } from 'vue'
import { useToast } from 'primevue/usetoast'

import { useNotificationsStore } from '@/stores/notifications'

const store = useNotificationsStore()
const toast = useToast()

watch(
  () => store.items.length,
  () => {
    while (store.items.length > 0) {
      const item = store.items.shift()
      if (!item) break
      toast.add({
        severity: item.severity,
        summary: item.summary,
        detail: item.detail,
        life: item.life,
      })
    }
  },
)
</script>

<template>
  <span class="toast-host" aria-hidden="true"></span>
</template>
