<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import { useToast } from 'primevue/usetoast'

import { errorMessage } from '@/api/client'
import { fetchDepartments, fetchPlantUnits } from '@/api/inventory'
import { downloadOrdersCsv, listOrders, type OrderFilters, type SummaryResponse } from '@/api/orders'
import OrderFiltersPanel from '@/components/OrderFilters.vue'
import OrderSections from '@/components/OrderSections.vue'
import OrderTable from '@/components/OrderTable.vue'
import SummaryCards from '@/components/SummaryCards.vue'
import type { Department, Order, PlantUnit } from '@/types/models'

const router = useRouter()
const toast = useToast()

const filters = reactive<OrderFilters>({ page: 1, page_size: 10, ordering: '-opened_at' })
const units = ref<PlantUnit[]>([])
const departments = ref<Department[]>([])
const data = ref<SummaryResponse | null>(null)
const loading = ref(false)
const sectionsLoading = ref(false)
const exporting = ref(false)
const searchTerm = ref('')

const sections = reactive<{ atrasadas: Order[]; vencendo: Order[]; noPrazo: Order[] }>({
  atrasadas: [],
  vencendo: [],
  noPrazo: [],
})

const totalPages = computed(() => {
  if (!data.value) return 1
  const pageSize = filters.page_size ?? 10
  return Math.max(1, Math.ceil(data.value.count / pageSize))
})

const summary = computed(
  () =>
    data.value?.summary ?? {
      total: 0,
      open: 0,
      overdue: 0,
      due_soon: 0,
      closed: 0,
      closed_period: 0,
    },
)

function isoDate(date: Date): string {
  return date.toISOString().slice(0, 10)
}

function shiftDays(days: number): string {
  const date = new Date()
  date.setDate(date.getDate() + days)
  return isoDate(date)
}

function sharedFilters(): OrderFilters {
  return {
    plant_unit: filters.plant_unit,
    department: filters.department,
    line: filters.line,
    asset: filters.asset,
    priority: filters.priority,
    search: filters.search,
    status: 'solicitada,aberta,em_execucao',
    ordering: 'due_date',
    page_size: 5,
  }
}

async function loadSections() {
  sectionsLoading.value = true
  try {
    const base = sharedFilters()
    const [overdue, soon, onTime] = await Promise.all([
      listOrders({ ...base, due_to: shiftDays(-1) }),
      listOrders({ ...base, due_from: shiftDays(0), due_to: shiftDays(5) }),
      listOrders({ ...base, due_from: shiftDays(6) }),
    ])
    sections.atrasadas = overdue.results
    sections.vencendo = soon.results
    sections.noPrazo = onTime.results
  } catch (error) {
    toast.add({
      severity: 'error',
      summary: 'Erro nas seções',
      detail: errorMessage(error),
      life: 4000,
    })
  } finally {
    sectionsLoading.value = false
  }
}

async function load() {
  loading.value = true
  try {
    data.value = await listOrders({ ...filters })
    await loadSections()
  } catch (error) {
    toast.add({
      severity: 'error',
      summary: 'Erro ao carregar ordens',
      detail: errorMessage(error),
      life: 4000,
    })
  } finally {
    loading.value = false
  }
}

let debounceTimer: number | undefined

function onFiltersChange(patch: Partial<OrderFilters>) {
  Object.assign(filters, patch)
  filters.page = 1
  window.clearTimeout(debounceTimer)
  debounceTimer = window.setTimeout(() => {
    void load()
  }, 250)
}

function clearFilters() {
  ;(['plant_unit', 'department', 'line', 'asset', 'status', 'priority', 'search'] as const).forEach(
    (key) => {
      filters[key] = undefined
    },
  )
  searchTerm.value = ''
  filters.page = 1
  void load()
}

function changePage(delta: number) {
  const next = (filters.page ?? 1) + delta
  if (next < 1 || next > totalPages.value) return
  filters.page = next
  void load()
}

function openOrder(order: Order) {
  void router.push({ name: 'order-detail', params: { id: order.id } })
}

async function exportCsv() {
  exporting.value = true
  try {
    const blob = await downloadOrdersCsv({ ...filters, page: undefined })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = 'ordens-manutencao.csv'
    document.body.appendChild(anchor)
    anchor.click()
    anchor.remove()
    URL.revokeObjectURL(url)
    toast.add({
      severity: 'success',
      summary: 'Exportação concluída',
      detail: 'O arquivo CSV foi gerado com os filtros aplicados.',
      life: 3000,
    })
  } catch (error) {
    const status = (error as { response?: { status?: number } })?.response?.status
    toast.add({
      severity: 'warn',
      summary: status === 404 ? 'Nada para exportar' : 'Falha na exportação',
      detail:
        status === 404
          ? 'Nenhuma ordem encontrada para os filtros aplicados.'
          : errorMessage(error),
      life: 4000,
    })
  } finally {
    exporting.value = false
  }
}

watch(
  () => filters.plant_unit,
  async (unit) => {
    departments.value = unit ? (await fetchDepartments({ plant_unit: unit })).results : []
  },
)

onMounted(async () => {
  try {
    units.value = (await fetchPlantUnits()).results
  } catch (error) {
    toast.add({ severity: 'error', summary: 'Unidades', detail: errorMessage(error), life: 4000 })
  }
  await load()
})
</script>

<template>
  <div class="stack">
    <div class="page-header">
      <div>
        <h1>Dashboard de manutenção</h1>
        <p>Ordens por unidade, departamento, linha e ativo — com destaque para prazos críticos.</p>
      </div>
      <div class="actions">
        <Button
          label="Exportar CSV"
          icon="pi pi-download"
          severity="secondary"
          :loading="exporting"
          @click="exportCsv"
        />
        <RouterLink :to="{ name: 'order-create' }">
          <Button label="Nova solicitação" icon="pi pi-plus" />
        </RouterLink>
      </div>
    </div>

    <SummaryCards :summary="summary" />

    <OrderSections
      :sections="sections"
      :counts="{
        atrasadas: summary.overdue,
        vencendo: summary.due_soon,
        noPrazo: Math.max(0, summary.open - summary.overdue - summary.due_soon),
      }"
      :loading="sectionsLoading"
      @open="openOrder"
    />

    <section class="card">
      <div class="card__title">
        <h2>Fila de ordens</h2>
        <div class="row">
          <InputText
            :model-value="searchTerm"
            placeholder="Buscar por número ou assunto"
            @update:model-value="
              (value) => {
                searchTerm = String(value)
                onFiltersChange({ search: searchTerm || undefined })
              }
            "
          />
          <Button label="Limpar filtros" text severity="secondary" @click="clearFilters" />
        </div>
      </div>

      <OrderFiltersPanel
        :filters="filters"
        :units="units"
        :departments="departments"
        @change="onFiltersChange"
      />

      <OrderTable :orders="data?.results ?? []" :loading="loading" @open="openOrder" />

      <div class="row" style="margin-top: 1rem">
        <span class="small muted">
          {{ data?.count ?? 0 }} ordem(ns) · página {{ filters.page }} de {{ totalPages }}
        </span>
        <div class="spacer" />
        <Button
          label="Anterior"
          icon="pi pi-chevron-left"
          text
          :disabled="(filters.page ?? 1) <= 1"
          @click="changePage(-1)"
        />
        <Button
          label="Próxima"
          icon="pi pi-chevron-right"
          icon-pos="right"
          text
          :disabled="(filters.page ?? 1) >= totalPages"
          @click="changePage(1)"
        />
      </div>
    </section>
  </div>
</template>
