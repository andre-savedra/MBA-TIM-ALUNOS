<script setup lang="ts">
import type { OrderSummary } from '@/types/models'

defineProps<{ summary: OrderSummary }>()
</script>

<template>
  <div class="grid grid--kpis">
    <div class="kpi">
      <span class="kpi__label">Ordens abertas</span>
      <span class="kpi__value">{{ summary.open }}</span>
      <span class="small muted">de {{ summary.total }} no filtro</span>
    </div>
    <div class="kpi kpi--danger">
      <span class="kpi__label">Atrasadas</span>
      <span class="kpi__value">{{ summary.overdue }}</span>
      <span class="small muted">prazo vencido</span>
    </div>
    <div class="kpi kpi--warning">
      <span class="kpi__label">Vencendo em até 5 dias</span>
      <span class="kpi__value">{{ summary.due_soon }}</span>
      <span class="small muted">atenção imediata</span>
    </div>
    <div class="kpi kpi--success">
      <span class="kpi__label">Encerradas</span>
      <span class="kpi__value">{{ summary.closed }}</span>
      <span class="small muted">no período filtrado</span>
    </div>
  </div>
</template>
