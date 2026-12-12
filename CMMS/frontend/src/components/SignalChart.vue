<script setup lang="ts">
import { computed } from 'vue'
import Chart from 'primevue/chart'
import {
  CategoryScale,
  Chart as ChartJS,
  Filler,
  Legend,
  LineElement,
  LinearScale,
  PointElement,
  Tooltip,
} from 'chart.js'

import type { SeriesResponse } from '@/api/types'

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Filler, Tooltip, Legend)

const props = withDefaults(
  defineProps<{
    series: SeriesResponse[]
    height?: number
  }>(),
  { height: 360 },
)

const colors = ['#0f766e', '#2563eb', '#d97706', '#dc2626', '#7c3aed']

const chartData = computed(() => ({
  datasets: props.series.map((item, index) => ({
    label: item.variable,
    data: item.points.map((point) => ({
      x: new Date(point.timestamp).getTime(),
      y: point.value,
    })),
    borderColor: colors[index % colors.length],
    backgroundColor: `${colors[index % colors.length]}22`,
    fill: false,
    tension: 0.2,
    spanGaps: false,
    pointRadius: 1.5,
    borderWidth: 2,
  })),
}))

const chartOptions = {
  responsive: true,
  maintainAspectRatio: false,
  animation: false,
  parsing: false,
  interaction: { mode: 'nearest', intersect: false },
  plugins: {
    legend: { display: true, position: 'bottom' },
    tooltip: {
      callbacks: {
        title: (items: Array<{ parsed: { x: number } }>) =>
          items[0] ? new Date(items[0].parsed.x).toLocaleString('pt-BR') : '',
      },
    },
  },
  scales: {
    x: {
      type: 'linear',
      ticks: {
        maxTicksLimit: 8,
        callback: (value: number | string) =>
          new Date(Number(value)).toLocaleTimeString('pt-BR', { hour12: false }),
      },
    },
    y: { beginAtZero: false },
  },
}
</script>

<template>
  <div :style="{ height: `${height}px` }" data-test="signal-chart">
    <Chart type="line" :data="chartData" :options="chartOptions" />
  </div>
</template>
