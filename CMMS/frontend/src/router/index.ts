import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { public: true, title: 'Entrar' },
  },
  {
    path: '/',
    component: () => import('@/layouts/AppLayout.vue'),
    children: [
      {
        path: '',
        name: 'dashboard',
        component: () => import('@/views/DashboardView.vue'),
        meta: { permission: 'dashboard.view', title: 'Dashboards' },
      },
      {
        path: 'inventory',
        name: 'inventory',
        component: () => import('@/views/InventoryView.vue'),
        meta: { permission: 'inventory.view', title: 'Inventário' },
      },
      {
        path: 'orders/new',
        name: 'order-create',
        component: () => import('@/views/OrderCreateView.vue'),
        meta: { permission: 'orders.create', title: 'Nova solicitação' },
      },
      {
        path: 'orders/:id',
        name: 'order-detail',
        component: () => import('@/views/OrderDetailView.vue'),
        meta: { permission: 'orders.view', title: 'Ordem de manutenção' },
      },
      {
        path: 'monitoring',
        name: 'monitoring',
        component: () => import('@/views/MonitoringView.vue'),
        meta: { permission: 'telemetry.view', title: 'Monitoramento' },
      },
      {
        path: 'production',
        name: 'production',
        component: () => import('@/views/ProductionView.vue'),
        meta: { permission: 'telemetry.view', title: 'Dados de produção' },
      },
      {
        path: 'ml',
        name: 'ml-training',
        component: () => import('@/views/MLTrainingView.vue'),
        meta: { permission: 'telemetry.view', title: 'Machine Learning' },
      },
      {
        path: 'reports',
        name: 'reports',
        component: () => import('@/views/ReportsView.vue'),
        meta: { permission: 'reports.view', title: 'Relatórios' },
      },
      {
        path: 'reports/:id',
        name: 'report-embed',
        component: () => import('@/views/ReportEmbedView.vue'),
        meta: { permission: 'reports.view', title: 'Relatório' },
      },
      {
        path: 'admin/users',
        name: 'admin-users',
        component: () => import('@/views/AdminUsersView.vue'),
        meta: { permission: 'admin.users', title: 'Usuários' },
      },
      {
        path: 'admin/api-keys',
        name: 'admin-api-keys',
        component: () => import('@/views/AdminApiKeysView.vue'),
        meta: { permission: 'admin.apikeys', title: 'Chaves de API' },
      },
      {
        path: 'admin/reports',
        name: 'admin-reports',
        component: () => import('@/views/AdminReportsView.vue'),
        meta: { permission: 'admin.users', title: 'Relatórios Power BI' },
      },
      {
        path: 'admin/mqtt',
        name: 'admin-mqtt',
        component: () => import('@/views/AdminMqttView.vue'),
        meta: { permission: 'admin.integrations', title: 'Broker MQTT' },
      },
      {
        path: 'admin/mcp',
        name: 'admin-mcp',
        component: () => import('@/views/AdminMcpView.vue'),
        meta: { permission: 'admin.integrations', title: 'Servidor MCP' },
      },
      {
        path: 'forbidden',
        name: 'forbidden',
        component: () => import('@/views/ForbiddenView.vue'),
        meta: { title: 'Acesso negado' },
      },
      {
        path: ':pathMatch(.*)*',
        name: 'not-found',
        component: () => import('@/views/NotFoundView.vue'),
        meta: { title: 'Página não encontrada' },
      },
    ],
  },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (!auth.ready) {
    await auth.restore()
  }
  if (to.meta.public) {
    if (to.name === 'login' && auth.isAuthenticated) return { name: 'dashboard' }
    return true
  }
  if (!auth.isAuthenticated) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  const permission = to.meta.permission as string | undefined
  if (permission && !auth.can(permission)) {
    return { name: 'forbidden' }
  }
  return true
})

export default router
