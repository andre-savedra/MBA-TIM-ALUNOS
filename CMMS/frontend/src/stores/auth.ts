import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { fetchMe, login as loginRequest, logoutRequest } from '@/api/auth'
import { clearAccessToken, refreshAccessToken } from '@/api/http'
import type { User } from '@/api/types'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const permissions = ref<string[]>([])
  const ready = ref(false)
  const loading = ref(false)

  const isAuthenticated = computed(() => Boolean(user.value))
  const role = computed(() => user.value?.role ?? '')

  function applySession(nextUser: User, nextPermissions: string[]): void {
    user.value = nextUser
    permissions.value = nextPermissions
  }

  function can(permission: string | undefined): boolean {
    if (!permission) return true
    return permissions.value.includes(permission)
  }

  async function login(email: string, password: string): Promise<void> {
    loading.value = true
    try {
      const data = await loginRequest(email, password)
      applySession(data.user, data.permissions)
      ready.value = true
    } finally {
      loading.value = false
    }
  }

  async function restore(): Promise<void> {
    if (ready.value) return
    if (user.value) {
      ready.value = true
      return
    }
    try {
      await refreshAccessToken()
      const data = await fetchMe()
      applySession(data, data.permissions ?? [])
    } catch {
      clearAccessToken()
      user.value = null
      permissions.value = []
    } finally {
      ready.value = true
    }
  }

  async function logout(): Promise<void> {
    try {
      await logoutRequest()
    } catch {
      // Logout é idempotente: mesmo sem rede limpamos a sessão local.
    } finally {
      clearAccessToken()
      user.value = null
      permissions.value = []
      ready.value = true
    }
  }

  function logoutLocal(): void {
    clearAccessToken()
    user.value = null
    permissions.value = []
  }

  return {
    user,
    permissions,
    ready,
    loading,
    isAuthenticated,
    role,
    can,
    login,
    restore,
    logout,
    logoutLocal,
    applySession,
  }
})
