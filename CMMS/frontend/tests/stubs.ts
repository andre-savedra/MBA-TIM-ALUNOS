import { defineComponent } from 'vue'

export const SelectStub = defineComponent({
  name: 'SelectStub',
  props: ['modelValue', 'options'],
  emits: ['update:modelValue', 'change'],
  template: '<div class="select-stub" />',
})

export const MultiSelectStub = defineComponent({
  name: 'MultiSelectStub',
  props: ['modelValue', 'options'],
  emits: ['update:modelValue', 'change'],
  template: '<div class="multiselect-stub" />',
})

export const DialogStub = defineComponent({
  name: 'DialogStub',
  props: ['visible', 'header'],
  emits: ['update:visible'],
  template: '<div v-if="visible" class="dialog-stub"><slot /></div>',
})

export const ChartStub = defineComponent({
  name: 'ChartStub',
  props: ['type', 'data', 'options'],
  template: '<div class="chart-stub" />',
})

export const ToggleSwitchStub = defineComponent({
  name: 'ToggleSwitchStub',
  props: ['modelValue'],
  emits: ['update:modelValue'],
  template: '<button class="toggle-stub" @click="$emit(\'update:modelValue\', !modelValue)" />',
})
