<script setup lang="ts">
import EmptyState from '@/components/EmptyState.vue'
import type { Order } from '@/api/types'

withDefaults(
  defineProps<{
    title: string
    variant: 'overdue' | 'soon' | 'ontime'
    count: number
    orders: Order[]
    limit?: number
  }>(),
  { limit: 5 },
)

const emit = defineEmits<{ select: [order: Order] }>()

function dueLabel(order: Order): string {
  if (!order.due_date) return 'Sem prazo'
  return new Date(`${order.due_date}T12:00:00`).toLocaleDateString('pt-BR')
}
</script>

<template>
  <section class="order-section" :class="variant">
    <header>
      <span>{{ title }}</span>
      <span class="badge" :class="variant === 'overdue' ? 'overdue' : variant === 'soon' ? 'soon' : 'ontime'">
        {{ count }}
      </span>
    </header>
    <div class="section-body">
      <template v-if="orders.length > 0">
        <button
          v-for="order in orders.slice(0, limit)"
          :key="order.id"
          type="button"
          class="mini-order"
          @click="emit('select', order)"
        >
          <span>
            <strong>OM-{{ order.number }}</strong>
            <small>{{ order.asset_detail?.name }}</small>
          </span>
          <span class="muted">{{ dueLabel(order) }}</span>
        </button>
      </template>
      <EmptyState
        v-else
        message="Nenhuma ordem nesta seção."
        :icon="variant === 'overdue' ? 'pi pi-check-circle' : 'pi pi-inbox'"
      />
    </div>
  </section>
</template>
