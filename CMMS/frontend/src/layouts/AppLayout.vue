<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useConfirm } from 'primevue/useconfirm'

import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const confirm = useConfirm()

const collapsed = ref(false)
const mobileOpen = ref(false)
const isMobile = ref(false)

const menu = [
  { label: 'Dashboards', icon: 'pi pi-chart-line', to: { name: 'dashboard' }, permission: 'dashboard.view' },
  { label: 'Inventário', icon: 'pi pi-sitemap', to: { name: 'inventory' }, permission: 'inventory.view' },
  { label: 'Monitoramento', icon: 'pi pi-desktop', to: { name: 'monitoring' }, permission: 'telemetry.view' },
  { label: 'Nova solicitação', icon: 'pi pi-plus-circle', to: { name: 'order-create' }, permission: 'orders.create' },
  { label: 'Dados de Produção', icon: 'pi pi-wave-pulse', to: { name: 'production' }, permission: 'telemetry.view' },
  { label: 'Relatórios', icon: 'pi pi-chart-pie', to: { name: 'reports' }, permission: 'reports.view' },
]

const adminMenu = [
  { label: 'Usuários', icon: 'pi pi-users', to: { name: 'admin-users' }, permission: 'admin.users' },
  { label: 'Chaves de API', icon: 'pi pi-key', to: { name: 'admin-api-keys' }, permission: 'admin.apikeys' },
  { label: 'Broker MQTT', icon: 'pi pi-wifi', to: { name: 'admin-mqtt' }, permission: 'admin.integrations' },
  { label: 'Relatórios Power BI', icon: 'pi pi-chart-bar', to: { name: 'admin-reports' }, permission: 'admin.users' },
  { label: 'Servidor MCP', icon: 'pi pi-microchip-ai', to: { name: 'admin-mcp' }, permission: 'admin.integrations' },
]

const visibleMenu = computed(() => menu.filter((item) => auth.can(item.permission)))
const visibleAdmin = computed(() => adminMenu.filter((item) => auth.can(item.permission)))
const roleLabel = computed(() => auth.user?.role_display ?? auth.user?.role ?? '')

function updateViewport(): void {
  isMobile.value = window.innerWidth <= 860
  if (!isMobile.value) mobileOpen.value = false
}

function toggleSidebar(): void {
  if (isMobile.value) {
    mobileOpen.value = !mobileOpen.value
  } else {
    collapsed.value = !collapsed.value
  }
}

function logout(): void {
  confirm.require({
    message: 'Encerrar a sessão neste dispositivo?',
    header: 'Sair',
    icon: 'pi pi-sign-out',
    acceptLabel: 'Sair',
    rejectLabel: 'Cancelar',
    accept: async () => {
      await auth.logout()
      await router.push({ name: 'login' })
    },
  })
}

watch(
  () => route.fullPath,
  () => {
    mobileOpen.value = false
  },
)

onMounted(() => {
  updateViewport()
  window.addEventListener('resize', updateViewport)
})

onBeforeUnmount(() => window.removeEventListener('resize', updateViewport))
</script>

<template>
  <div class="app-shell">
    <div
      v-if="mobileOpen"
      class="sidebar-backdrop"
      aria-hidden="true"
      @click="mobileOpen = false"
    ></div>
    <aside class="sidebar" :class="{ collapsed, open: mobileOpen }">
      <div class="brand">
        <div class="brand-mark">CS</div>
        <div class="brand-text">
          <strong>CMMS SENAI</strong>
          <small>Gestão da manutenção</small>
        </div>
      </div>
      <nav class="nav-group" aria-label="Menu principal">
        <RouterLink
          v-for="item in visibleMenu"
          :key="item.label"
          :to="item.to"
          class="nav-item"
        >
          <i :class="item.icon"></i>
          <span>{{ item.label }}</span>
        </RouterLink>
        <template v-if="visibleAdmin.length > 0">
          <div class="nav-label">Administração</div>
          <RouterLink
            v-for="item in visibleAdmin"
            :key="item.label"
            :to="item.to"
            class="nav-item"
          >
            <i :class="item.icon"></i>
            <span>{{ item.label }}</span>
          </RouterLink>
        </template>
      </nav>
      <div class="sidebar-footer">
        <div class="user-chip">
          <strong>{{ auth.user?.display_name }}</strong>
          <span>{{ roleLabel }}</span>
        </div>
        <button type="button" class="nav-item" @click="logout">
          <i class="pi pi-sign-out"></i>
          <span>Sair</span>
        </button>
      </div>
    </aside>

    <div class="main-area">
      <header class="topbar">
        <button
          type="button"
          class="p-button p-button-text p-button-rounded mobile-toggle"
          aria-label="Abrir menu"
          @click="toggleSidebar"
        >
          <i class="pi pi-bars"></i>
        </button>
        <button
          type="button"
          class="p-button p-button-text p-button-rounded hide-mobile"
          :aria-label="collapsed ? 'Expandir menu' : 'Recolher menu'"
          @click="toggleSidebar"
        >
          <i :class="collapsed ? 'pi pi-angle-right' : 'pi pi-angle-left'"></i>
        </button>
        <h1>{{ route.meta.title ?? 'CMMS SENAI' }}</h1>
        <div class="spacer"></div>
        <RouterLink
          v-if="auth.can('orders.create')"
          :to="{ name: 'order-create' }"
          class="p-button p-button-sm p-button-outlined"
        >
          <i class="pi pi-plus"></i>
          <span class="hide-mobile">Nova solicitação</span>
        </RouterLink>
      </header>
      <main class="page">
        <RouterView />
      </main>
    </div>
  </div>
</template>
