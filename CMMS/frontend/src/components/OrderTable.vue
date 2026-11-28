<script setup lang="ts">
import type { Order } from '@/types/models'

import DeadlineBadge from './DeadlineBadge.vue'
import StatusBadge from './StatusBadge.vue'

defineProps<{ orders: Order[]; loading?: boolean }>()

const emit = defineEmits<{ (event: 'open', order: Order): void }>()

function formatDate(value: string | null): string {
  if (!value) return '—'
  const [year, month, day] = value.split('-')
  return `${day}/${month}/${year}`
}
</script>

<template>
  <div class="table-wrap">
    <table class="data-table">
      <thead>
        <tr>
          <th>Número</th>
          <th>Ativo</th>
          <th>Unidade / Linha</th>
          <th>Assunto</th>
          <th>Situação</th>
          <th>Prioridade</th>
          <th>Responsável</th>
          <th>Prazo</th>
          <th>Sinalização</th>
        </tr>
      </thead>
      <tbody>
        <template v-if="loading">
          <tr>
            <td colspan="9" class="muted">Carregando ordens…</td>
          </tr>
        </template>
        <template v-else-if="orders.length === 0">
          <tr>
            <td colspan="9" class="muted">Nenhuma ordem encontrada com os filtros atuais.</td>
          </tr>
        </template>
        <template v-else>
          <tr
            v-for="order in orders"
            :key="order.id"
            class="is-clickable"
            tabindex="0"
            @click="emit('open', order)"
            @keydown.enter="emit('open', order)"
          >
            <td><strong>{{ order.number }}</strong></td>
            <td>
              <div>{{ order.asset_name }}</div>
              <small class="muted">{{ order.asset_code }}</small>
            </td>
            <td>
              <div>{{ order.plant_unit_name }}</div>
              <small class="muted">{{ order.line_name }}</small>
            </td>
            <td>{{ order.title }}</td>
            <td><StatusBadge :status="order.status" /></td>
            <td>
              <span class="badge" :class="order.priority === 'critica' ? 'badge--danger' : ''">
                {{ order.priority_display }}
              </span>
            </td>
            <td>{{ order.assignee_name ?? '—' }}</td>
            <td>{{ formatDate(order.due_date) }}</td>
            <td><DeadlineBadge :state="order.deadline_state" /></td>
          </tr>
        </template>
      </tbody>
    </table>
  </div>
</template>
