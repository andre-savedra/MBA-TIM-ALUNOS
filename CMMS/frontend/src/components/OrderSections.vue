<script setup lang="ts">
import type { Order } from '@/types/models'

import DeadlineBadge from './DeadlineBadge.vue'

defineProps<{
  sections: { atrasadas: Order[]; vencendo: Order[]; noPrazo: Order[] }
  counts: { atrasadas: number; vencendo: number; noPrazo: number }
  loading?: boolean
}>()

const emit = defineEmits<{ (event: 'open', order: Order): void }>()
</script>

<template>
  <div class="grid grid--3">
    <section class="card" aria-labelledby="section-atrasadas">
      <div class="card__title">
        <h2 id="section-atrasadas">Atrasadas</h2>
        <span class="badge badge--danger">{{ counts.atrasadas }}</span>
      </div>
      <div v-if="loading" class="muted small">Carregando…</div>
      <div v-else-if="sections.atrasadas.length === 0" class="empty-state">
        Nenhuma ordem atrasada. Bom trabalho!
      </div>
      <ul v-else class="section-list">
        <li
          v-for="order in sections.atrasadas"
          :key="order.id"
          class="section-item"
          tabindex="0"
          @click="emit('open', order)"
          @keydown.enter="emit('open', order)"
        >
          <div>
            <strong>{{ order.number }}</strong>
            <div class="small muted">{{ order.asset_name }} · {{ order.title }}</div>
          </div>
          <DeadlineBadge :state="order.deadline_state" />
        </li>
      </ul>
    </section>

    <section class="card" aria-labelledby="section-vencendo">
      <div class="card__title">
        <h2 id="section-vencendo">Vencendo em até 5 dias</h2>
        <span class="badge badge--warning">{{ counts.vencendo }}</span>
      </div>
      <div v-if="loading" class="muted small">Carregando…</div>
      <div v-else-if="sections.vencendo.length === 0" class="empty-state">
        Nenhuma ordem vencendo nos próximos cinco dias.
      </div>
      <ul v-else class="section-list">
        <li
          v-for="order in sections.vencendo"
          :key="order.id"
          class="section-item"
          tabindex="0"
          @click="emit('open', order)"
          @keydown.enter="emit('open', order)"
        >
          <div>
            <strong>{{ order.number }}</strong>
            <div class="small muted">{{ order.asset_name }} · {{ order.title }}</div>
          </div>
          <DeadlineBadge :state="order.deadline_state" />
        </li>
      </ul>
    </section>

    <section class="card" aria-labelledby="section-prazo">
      <div class="card__title">
        <h2 id="section-prazo">Dentro do prazo</h2>
        <span class="badge badge--success">{{ counts.noPrazo }}</span>
      </div>
      <div v-if="loading" class="muted small">Carregando…</div>
      <div v-else-if="sections.noPrazo.length === 0" class="empty-state">
        Nenhuma ordem aberta com prazo confortável.
      </div>
      <ul v-else class="section-list">
        <li
          v-for="order in sections.noPrazo"
          :key="order.id"
          class="section-item"
          tabindex="0"
          @click="emit('open', order)"
          @keydown.enter="emit('open', order)"
        >
          <div>
            <strong>{{ order.number }}</strong>
            <div class="small muted">{{ order.asset_name }} · {{ order.title }}</div>
          </div>
          <DeadlineBadge :state="order.deadline_state" />
        </li>
      </ul>
    </section>
  </div>
</template>
