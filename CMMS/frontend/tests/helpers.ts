import { createPinia, setActivePinia } from 'pinia'
import PrimeVue from 'primevue/config'
import ConfirmationService from 'primevue/confirmationservice'
import ToastService from 'primevue/toastservice'
import { createMemoryHistory, createRouter } from 'vue-router'
import { mount } from '@vue/test-utils'
import type { Component } from 'vue'

import { useAuthStore } from '@/stores/auth'
import type { Role, User } from '@/api/types'

export function testUser(role: Role = 'admin', overrides: Partial<User> = {}): User {
  return {
    id: `user-${role}`,
    email: `${role}@cmms.local`,
    first_name: 'Usuário',
    last_name: role,
    display_name: `Usuário ${role}`,
    role,
    role_display: role,
    is_active: true,
    ...overrides,
  }
}

const stub = { template: '<div />' }

export function makeRouter() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'dashboard', component: stub },
      { path: '/login', name: 'login', component: stub },
      { path: '/inventory', name: 'inventory', component: stub },
      { path: '/orders/new', name: 'order-create', component: stub },
      { path: '/orders/:id', name: 'order-detail', component: stub },
      { path: '/monitoring', name: 'monitoring', component: stub },
      { path: '/production', name: 'production', component: stub },
      { path: '/production/ml', name: 'ml', component: stub },
      { path: '/reports', name: 'reports', component: stub },
      { path: '/reports/:id', name: 'report-embed', component: stub },
      { path: '/admin/users', name: 'admin-users', component: stub },
      { path: '/admin/api-keys', name: 'admin-api-keys', component: stub },
      { path: '/admin/reports', name: 'admin-reports', component: stub },
      { path: '/admin/mqtt', name: 'admin-mqtt', component: stub },
      { path: '/admin/mcp', name: 'admin-mcp', component: stub },
      { path: '/forbidden', name: 'forbidden', component: stub },
      { path: '/:pathMatch(.*)*', name: 'not-found', component: stub },
    ],
  })
}

export interface MountOptions {
  route?: string
  permissions?: string[]
  role?: Role
  stubs?: Record<string, boolean | Component>
}

export async function mountView(component: Component, options: MountOptions = {}) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  const role = options.role ?? 'admin'
  const defaults: Record<Role, string[]> = {
    admin: [
      'inventory.view',
      'inventory.manage',
      'orders.view',
      'orders.create',
      'orders.manage',
      'orders.transition',
      'orders.assign',
      'orders.close',
      'orders.reopen',
      'orders.cancel',
      'dashboard.view',
      'telemetry.view',
      'telemetry.manage',
      'reports.view',
      'admin.users',
      'admin.apikeys',
      'admin.integrations',
    ],
    analista_manutencao: [
      'inventory.view',
      'inventory.manage',
      'orders.view',
      'orders.create',
      'orders.manage',
      'orders.transition',
      'orders.assign',
      'orders.close',
      'orders.reopen',
      'orders.cancel',
      'dashboard.view',
      'telemetry.view',
      'telemetry.manage',
      'reports.view',
    ],
    manutencao: [
      'inventory.view',
      'orders.view',
      'orders.transition',
      'orders.close',
      'dashboard.view',
      'telemetry.view',
      'reports.view',
    ],
    operador: [
      'inventory.view',
      'orders.view',
      'orders.create',
      'dashboard.view',
      'telemetry.view',
      'reports.view',
    ],
  }
  auth.applySession(testUser(role), options.permissions ?? defaults[role])
  auth.ready = true

  const router = makeRouter()
  await router.push(options.route ?? '/')
  await router.isReady()

  const wrapper = mount(component, {
    global: {
      plugins: [pinia, router, PrimeVue, ToastService, ConfirmationService],
      stubs: options.stubs,
    },
    attachTo: document.body,
  })
  return { wrapper, router, auth, pinia }
}

export function flush(): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, 0))
}
