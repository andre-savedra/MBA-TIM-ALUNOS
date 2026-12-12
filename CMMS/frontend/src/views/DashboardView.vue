<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Button from 'primevue/button'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import Select from 'primevue/select'

import AutocompleteInput from '@/components/AutocompleteInput.vue'
import DueBadge from '@/components/DueBadge.vue'
import EmptyState from '@/components/EmptyState.vue'
import OrderSection from '@/components/OrderSection.vue'
import PageHeader from '@/components/PageHeader.vue'
import StatCard from '@/components/StatCard.vue'
import StatusTag from '@/components/StatusTag.vue'
import {
  autocompleteAssets,
  autocompleteLines,
  fetchAsset,
  fetchLine,
  listDepartments,
  listPlantUnits,
} from '@/api/inventory'
import { exportOrders, downloadBlob, listOrders, type OrderFilters } from '@/api/orders'
import { apiErrorMessage } from '@/api/http'
import type {
  AutocompleteItem,
  Department,
  Order,
  OrderListResponse,
  PlantUnit,
} from '@/api/types'
import { useNotificationsStore } from '@/stores/notifications'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const notifications = useNotificationsStore()
const auth = useAuthStore()

const units = ref<PlantUnit[]>([])
const departments = ref<Department[]>([])
const data = ref<OrderListResponse | null>(null)
const loading = ref(false)
const exporting = ref(false)
const assetSelection = ref<AutocompleteItem | null>(null)
const lineSelection = ref<AutocompleteItem | null>(null)

const filters = reactive({
  plant_unit: '',
  department: '',
  status: '',
  priority: '',
  due_from: '',
  due_to: '',
  ordering: 'due_date',
  page: 1,
  page_size: 10,
})

const statusOptions = [
  { label: 'Solicitadas', value: 'solicitada' },
  { label: 'Abertas', value: 'aberta' },
  { label: 'Em execução', value: 'em_execucao' },
  { label: 'Encerradas', value: 'encerrada' },
  { label: 'Canceladas', value: 'cancelada' },
]

const priorityOptions = [
  { label: 'Baixa', value: 'baixa' },
  { label: 'Média', value: 'media' },
  { label: 'Alta', value: 'alta' },
  { label: 'Crítica', value: 'critica' },
]

const orderingOptions = [
  { label: 'Prazo mais próximo', value: 'due_date' },
  { label: 'Prazo mais distante', value: '-due_date' },
  { label: 'Prioridade', value: '-priority' },
  { label: 'Abertura mais recente', value: '-opened_at' },
  { label: 'Número da ordem', value: 'number' },
]

const filteredDepartments = computed(() =>
  filters.plant_unit
    ? departments.value.filter((item) => item.plant_unit === filters.plant_unit)
    : departments.value,
)

const summary = computed(
  () =>
    data.value?.summary ?? {
      total: 0,
      open_total: 0,
      overdue: 0,
      due_soon: 0,
      on_time: 0,
      closed: 0,
      closed_late: 0,
      due_soon_days: 5,
      requests: 0,
    },
)

const sections = computed(() => {
  if (data.value?.sections) return data.value.sections
  const grouped: Record<string, Order[]> = { atrasada: [], vencendo: [], no_prazo: [] }
  for (const order of data.value?.results ?? []) {
    grouped[order.due_state]?.push(order)
  }
  return grouped
})

const activeFilterCount = computed(
  () =>
    [
      filters.plant_unit,
      filters.department,
      filters.status,
      filters.priority,
      filters.due_from,
      filters.due_to,
      assetSelection.value?.id,
      lineSelection.value?.id,
    ].filter(Boolean).length,
)

const totalPages = computed(() =>
  Math.max(1, Math.ceil((data.value?.count ?? 0) / filters.page_size)),
)

function buildParams(includePagination = true): OrderFilters {
  const params: OrderFilters = {}
  if (filters.plant_unit) params.plant_unit = filters.plant_unit
  if (filters.department) params.department = filters.department
  if (filters.status) params.status = filters.status
  if (filters.priority) params.priority = filters.priority
  if (filters.due_from) params.due_from = filters.due_from
  if (filters.due_to) params.due_to = filters.due_to
  if (assetSelection.value?.id) params.asset = assetSelection.value.id
  if (lineSelection.value?.id) params.line = lineSelection.value.id
  params.ordering = filters.ordering
  if (includePagination) {
    params.page = filters.page
    params.page_size = filters.page_size
  }
  return params
}

function syncUrl(): void {
  const query: Record<string, string> = {}
  const params = buildParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') query[key] = String(value)
  }
  const current = JSON.stringify(route.query)
  if (current !== JSON.stringify(query)) {
    void router.replace({ query })
  }
}

async function loadOrders(): Promise<void> {
  loading.value = true
  try {
    data.value = await listOrders(buildParams())
    if (filters.page > totalPages.value) {
      filters.page = totalPages.value
      data.value = await listOrders(buildParams())
    }
    syncUrl()
  } catch (error) {
    notifications.error('Falha ao carregar ordens', apiErrorMessage(error))
  } finally {
    loading.value = false
  }
}

async function loadReference(): Promise<void> {
  try {
    const [unitPage, departmentPage] = await Promise.all([
      listPlantUnits(),
      listDepartments(),
    ])
    units.value = unitPage.results
    departments.value = departmentPage.results
  } catch (error) {
    notifications.error('Falha ao carregar filtros', apiErrorMessage(error))
  }
}

async function restoreFromQuery(): Promise<void> {
  const query = route.query
  filters.plant_unit = typeof query.plant_unit === 'string' ? query.plant_unit : ''
  filters.department = typeof query.department === 'string' ? query.department : ''
  filters.status = typeof query.status === 'string' ? query.status : ''
  filters.priority = typeof query.priority === 'string' ? query.priority : ''
  filters.due_from = typeof query.due_from === 'string' ? query.due_from : ''
  filters.due_to = typeof query.due_to === 'string' ? query.due_to : ''
  filters.ordering = typeof query.ordering === 'string' ? query.ordering : 'due_date'
  filters.page = Number(query.page ?? 1) || 1
  filters.page_size = Number(query.page_size ?? 10) || 10
  if (typeof query.asset === 'string' && query.asset) {
    try {
      const asset = await fetchAsset(query.asset)
      assetSelection.value = {
        id: asset.id,
        name: asset.name,
        code: asset.code,
        label: asset.hierarchy?.label ?? asset.name,
      }
    } catch {
      assetSelection.value = null
    }
  }
  if (typeof query.line === 'string' && query.line) {
    try {
      const line = await fetchLine(query.line)
      lineSelection.value = {
        id: line.id,
        name: line.name,
        code: line.code,
        label: `${line.plant_unit_name ?? ''} / ${line.department_name ?? ''} / ${line.name}`,
      }
    } catch {
      lineSelection.value = null
    }
  }
}

function applyFilters(): void {
  filters.page = 1
  void loadOrders()
}

function clearFilters(): void {
  filters.plant_unit = ''
  filters.department = ''
  filters.status = ''
  filters.priority = ''
  filters.due_from = ''
  filters.due_to = ''
  filters.ordering = 'due_date'
  filters.page = 1
  assetSelection.value = null
  lineSelection.value = null
  void loadOrders()
}

function goToPage(page: number): void {
  if (page < 1 || page > totalPages.value) return
  filters.page = page
  void loadOrders()
}

function openOrder(order: Order): void {
  void router.push({ name: 'order-detail', params: { id: order.id } })
}

function formatDate(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value.length <= 10 ? `${value}T12:00:00` : value)
  return date.toLocaleDateString('pt-BR')
}

async function runExport(): Promise<void> {
  if (!data.value || data.value.count === 0) {
    notifications.warning(
      'Nada para exportar',
      'Nenhuma ordem atende aos filtros atuais.',
    )
    return
  }
  exporting.value = true
  try {
    const blob = await exportOrders(buildParams(false))
    const stamp = new Date().toISOString().slice(0, 10)
    downloadBlob(blob, `ordens-manutencao-${stamp}.csv`)
    notifications.success('Exportação gerada', 'O arquivo CSV foi baixado.')
  } catch (error: any) {
    if (error?.response?.status === 404) {
      notifications.warning('Nada para exportar', 'Nenhuma ordem atende aos filtros atuais.')
    } else {
      notifications.error('Falha ao exportar', apiErrorMessage(error))
    }
  } finally {
    exporting.value = false
  }
}

onMounted(async () => {
  await Promise.all([loadReference(), restoreFromQuery()])
  await loadOrders()
})
</script>

<template>
  <div>
    <PageHeader
      title="Dashboards de manutenção"
      subtitle="Acompanhe a fila de trabalho por unidade, linha, ativo e prazo."
    >
      <template #actions>
        <Button
          label="Exportar CSV"
          icon="pi pi-download"
          outlined
          :loading="exporting"
          data-test="export"
          @click="runExport"
        />
        <Button
          v-if="auth.can('orders.create')"
          label="Nova solicitação"
          icon="pi pi-plus"
          @click="router.push({ name: 'order-create' })"
        />
      </template>
    </PageHeader>

    <div class="stat-grid" data-test="stats">
      <StatCard
        label="Ordens abertas"
        :value="summary.open_total"
        icon="pi pi-briefcase"
        tone="primary"
      />
      <StatCard
        label="Atrasadas"
        :value="summary.overdue"
        icon="pi pi-exclamation-triangle"
        tone="danger"
      />
      <StatCard
        label="Vencendo em até 5 dias"
        :value="summary.due_soon"
        icon="pi pi-clock"
        tone="warning"
      />
      <StatCard
        label="Encerradas no período"
        :value="summary.closed"
        icon="pi pi-check-circle"
        tone="success"
      />
    </div>

    <section class="card">
      <div class="card-title">
        <h3>Filtros</h3>
        <span class="hint">{{ activeFilterCount }} filtro(s) ativo(s)</span>
      </div>
      <div class="filters-grid">
        <div class="field">
          <label for="filter-unit">Unidade fabril</label>
          <Select
            id="filter-unit"
            v-model="filters.plant_unit"
            :options="units"
            option-label="name"
            option-value="id"
            placeholder="Todas"
            show-clear
            @change="filters.department = ''"
          />
        </div>
        <div class="field">
          <label for="filter-department">Departamento</label>
          <Select
            id="filter-department"
            v-model="filters.department"
            :options="filteredDepartments"
            option-label="name"
            option-value="id"
            placeholder="Todos"
            show-clear
          />
        </div>
        <div class="field">
          <label for="filter-line">Linha de produção</label>
          <AutocompleteInput
            id="filter-line"
            v-model="lineSelection"
            :search="autocompleteLines"
            placeholder="Buscar linha (mín. 3 letras)"
            input-id="filter-line"
          />
        </div>
        <div class="field">
          <label for="filter-asset">Ativo</label>
          <AutocompleteInput
            id="filter-asset"
            v-model="assetSelection"
            :search="autocompleteAssets"
            placeholder="Buscar ativo (mín. 3 letras)"
            input-id="filter-asset"
          />
        </div>
        <div class="field">
          <label for="filter-status">Situação</label>
          <Select
            id="filter-status"
            v-model="filters.status"
            :options="statusOptions"
            option-label="label"
            option-value="value"
            placeholder="Todas"
            show-clear
          />
        </div>
        <div class="field">
          <label for="filter-priority">Prioridade</label>
          <Select
            id="filter-priority"
            v-model="filters.priority"
            :options="priorityOptions"
            option-label="label"
            option-value="value"
            placeholder="Todas"
            show-clear
          />
        </div>
        <div class="field">
          <label for="filter-due-from">Prazo de</label>
          <input id="filter-due-from" v-model="filters.due_from" type="date" class="p-inputtext" />
        </div>
        <div class="field">
          <label for="filter-due-to">Prazo até</label>
          <input id="filter-due-to" v-model="filters.due_to" type="date" class="p-inputtext" />
        </div>
      </div>
      <div class="flex gap-2 flex-wrap mt-4">
        <Button label="Aplicar filtros" icon="pi pi-filter" @click="applyFilters" />
        <Button label="Limpar" icon="pi pi-filter-slash" text @click="clearFilters" />
      </div>
    </section>

    <div class="sections-grid mt-4">
      <OrderSection
        title="Atrasadas"
        variant="overdue"
        :count="summary.overdue"
        :orders="sections.atrasada ?? []"
        @select="openOrder"
      />
      <OrderSection
        title="Vencendo em até 5 dias"
        variant="soon"
        :count="summary.due_soon"
        :orders="sections.vencendo ?? []"
        @select="openOrder"
      />
      <OrderSection
        title="Dentro do prazo"
        variant="ontime"
        :count="summary.on_time"
        :orders="sections.no_prazo ?? []"
        @select="openOrder"
      />
    </div>

    <section class="card">
      <div class="card-title">
        <h3>Ordens de manutenção</h3>
        <div class="flex align-center gap-2">
          <span class="hint">{{ data?.count ?? 0 }} resultado(s)</span>
          <Select
            v-model="filters.ordering"
            :options="orderingOptions"
            option-label="label"
            option-value="value"
            size="small"
            aria-label="Ordenação"
            @change="applyFilters"
          />
        </div>
      </div>
      <div class="table-wrap">
        <DataTable
          :value="data?.results ?? []"
          :loading="loading"
          data-key="id"
          responsive-layout="scroll"
          size="small"
          @row-click="(event: any) => openOrder(event.data)"
        >
          <Column field="number" header="OM" style="width: 90px">
            <template #body="{ data: row }">
              <strong>#{{ row.number }}</strong>
            </template>
          </Column>
          <Column header="Ativo">
            <template #body="{ data: row }">
              <div>{{ row.asset_detail?.name }}</div>
              <small class="muted">{{ row.asset_detail?.code }}</small>
            </template>
          </Column>
          <Column header="Linha" class="hide-mobile">
            <template #body="{ data: row }">
              {{ row.asset_detail?.line_name }}
            </template>
          </Column>
          <Column header="Situação" style="width: 130px">
            <template #body="{ data: row }">
              <StatusTag :status="row.status" />
            </template>
          </Column>
          <Column header="Prioridade" style="width: 110px">
            <template #body="{ data: row }">
              {{ row.priority_display }}
            </template>
          </Column>
          <Column header="Responsável">
            <template #body="{ data: row }">
              <span :class="{ 'text-danger': row.assignee_active === false }">
                {{ row.assignee_display }}
              </span>
            </template>
          </Column>
          <Column header="Prazo" style="width: 220px">
            <template #body="{ data: row }">
              <div class="flex align-center gap-2 flex-wrap">
                <span>{{ formatDate(row.due_date) }}</span>
                <DueBadge v-if="['solicitada', 'aberta', 'em_execucao'].includes(row.status)" :state="row.due_state" />
                <StatusTag v-if="row.closed_late" status="cancelada" />
              </div>
            </template>
          </Column>
          <template #empty>
            <EmptyState
              message="Nenhuma ordem encontrada com os filtros atuais."
              hint="Ajuste ou limpe os filtros para ver mais resultados."
            />
          </template>
        </DataTable>
      </div>
      <div class="pagination-bar">
        <span class="muted">
          Mostrando {{ data?.results.length ?? 0 }} de {{ data?.count ?? 0 }}
        </span>
        <div class="flex align-center gap-2">
          <Button icon="pi pi-angle-double-left" text :disabled="filters.page <= 1" @click="goToPage(1)" />
          <Button icon="pi pi-angle-left" text :disabled="filters.page <= 1" @click="goToPage(filters.page - 1)" />
          <span class="muted">Página {{ filters.page }} de {{ totalPages }}</span>
          <Button icon="pi pi-angle-right" text :disabled="filters.page >= totalPages" @click="goToPage(filters.page + 1)" />
          <Button icon="pi pi-angle-double-right" text :disabled="filters.page >= totalPages" @click="goToPage(totalPages)" />
        </div>
      </div>
    </section>
  </div>
</template>
