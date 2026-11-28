<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Button from 'primevue/button'

import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const menuOpen = ref(false)

interface MenuItem {
  label: string
  icon: string
  route: string
  capability: string
}

const allItems: MenuItem[] = [
  { label: 'Dashboard', icon: 'pi pi-chart-line', route: 'dashboard', capability: 'dashboard.view' },
  { label: 'Inventário', icon: 'pi pi-sitemap', route: 'inventory', capability: 'inventory.view' },
  { label: 'Dados de Produção', icon: 'pi pi-wave-pulse', route: 'production', capability: 'telemetry.view' },
  { label: 'Relatórios', icon: 'pi pi-chart-bar', route: 'reports', capability: 'powerbi.view' },
  { label: 'Administração', icon: 'pi pi-cog', route: 'admin', capability: 'admin.users' },
]

const menuItems = computed(() => allItems.filter((item) => auth.can(item.capability)))
const pageTitle = computed(() => (route.meta.title as string | undefined) ?? 'CMMS-SENAI')
const initials = computed(() =>
  (auth.displayName || '?')
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join(''),
)

const roleLabels: Record<string, string> = {
  admin: 'Administrador',
  manutencao: 'Manutenção',
  operador: 'Operador',
  analista_manutencao: 'Analista de manutenção',
}

function closeMenu() {
  menuOpen.value = false
}

async function handleLogout() {
  await auth.logout()
  router.push({ name: 'login' })
}
</script>

<template>
  <div class="app-shell">
    <div v-if="menuOpen" class="sidebar-backdrop" @click="closeMenu" />

    <aside class="sidebar" :class="{ 'sidebar--open': menuOpen }">
      <div class="sidebar__brand">
        <div class="sidebar__logo">CM</div>
        <div>
          <div class="sidebar__title">CMMS-SENAI</div>
          <div class="sidebar__subtitle">Gestão da manutenção</div>
        </div>
      </div>

      <nav aria-label="Menu principal">
        <RouterLink
          v-for="item in menuItems"
          :key="item.route"
          :to="{ name: item.route }"
          class="nav-link"
          :class="{ 'nav-link--active': route.name === item.route }"
          @click="closeMenu"
        >
          <i :class="item.icon" aria-hidden="true" />
          <span>{{ item.label }}</span>
        </RouterLink>
      </nav>

      <div class="sidebar__footer">
        <div>{{ auth.displayName }}</div>
        <div class="small">{{ roleLabels[auth.user?.role ?? ''] ?? auth.user?.role }}</div>
      </div>
    </aside>

    <div class="main-area">
      <header class="topbar">
        <div class="topbar__left">
          <Button
            class="mobile-menu-button"
            icon="pi pi-bars"
            text
            severity="secondary"
            aria-label="Abrir menu"
            @click="menuOpen = !menuOpen"
          />
          <span class="topbar__title">{{ pageTitle }}</span>
        </div>

        <div class="topbar__user">
          <span class="avatar" aria-hidden="true">{{ initials }}</span>
          <div class="row">
            <span class="small">{{ roleLabels[auth.user?.role ?? ''] ?? '' }}</span>
            <Button
              icon="pi pi-sign-out"
              text
              severity="secondary"
              aria-label="Sair"
              v-tooltip.bottom="'Sair'"
              @click="handleLogout"
            />
          </div>
        </div>
      </header>

      <main class="content">
        <RouterView />
      </main>
    </div>
  </div>
</template>
