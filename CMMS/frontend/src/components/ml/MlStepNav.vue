<script setup lang="ts">
defineProps<{
  step: number
  steps: Array<{ id: number; label: string }>
  maxStep: number
}>()

const emit = defineEmits<{ select: [value: number] }>()
</script>

<template>
  <nav class="ml-steps" aria-label="Etapas do treinamento">
    <button
      v-for="item in steps"
      :key="item.id"
      type="button"
      class="ml-step"
      :class="{ active: step === item.id, done: step > item.id }"
      :disabled="item.id > maxStep"
      :data-test="`step-tab-${item.id}`"
      @click="emit('select', item.id)"
    >
      <span class="ml-step-number">{{ item.id }}</span>
      <span>{{ item.label }}</span>
    </button>
  </nav>
</template>

<style scoped>
.ml-steps {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
  margin-top: 16px;
}

.ml-step {
  display: flex;
  align-items: center;
  gap: 10px;
  border: 1px solid var(--cmms-border);
  border-radius: 12px;
  background: var(--cmms-surface);
  padding: 10px 12px;
  font-size: 0.86rem;
  font-family: inherit;
  color: var(--cmms-muted);
  cursor: pointer;
  text-align: left;
}

.ml-step:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.ml-step.active {
  border-color: var(--cmms-primary);
  background: #f0fdfa;
  color: var(--cmms-ink);
  font-weight: 650;
}

.ml-step.done .ml-step-number {
  background: var(--cmms-primary);
  color: #ffffff;
}

.ml-step-number {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: #e2e8f0;
  color: #334155;
  display: grid;
  place-items: center;
  font-weight: 700;
  font-size: 0.8rem;
  flex-shrink: 0;
}

@media (max-width: 860px) {
  .ml-steps {
    grid-template-columns: 1fr 1fr;
  }
}
</style>
