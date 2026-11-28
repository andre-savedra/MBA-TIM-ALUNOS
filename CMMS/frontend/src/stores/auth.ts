import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { loginRequest, logoutRequest, meRequest, refreshRequest } from '@/api/auth'
import { tokenStore } from '@/api/token'
import type { User } from '@/types/models'

export const useAuthStore = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const loading = ref(false)
  const restoring = ref(false)

  const isAuthenticated = computed(() => user.value !== null)
  const capabilities = computed(() => user.value?.capabilities ?? [])
  const isAdmin = computed(() => user.value?.role === 'admin')
  const displayName = computed(() => user.value?.full_name || user.value?.email || '')

  function can(capability: string): boolean {
    return capabilities.value.includes(capability)
  }

  async function login(email: string, password: string): Promise<void> {
    loading.value = true
    try {
      const data = await loginRequest(email, password)
      tokenStore.set(data.access)
      user.value = data.user
    } finally {
      loading.value = false
    }
  }

  async function restore(): Promise<boolean> {
    if (user.value) return true
    restoring.value = true
    try {
      const data = await refreshRequest()
      tokenStore.set(data.access)
      user.value = data.user
      return true
    } catch {
      tokenStore.set(null)
      user.value = null
      return false
    } finally {
      restoring.value = false
    }
  }

  async function fetchMe(): Promise<void> {
    const data = await meRequest()
    user.value = { ...(user.value as User), ...data }
  }

  async function logout(): Promise<void> {
    try {
      await logoutRequest()
    } finally {
      tokenStore.set(null)
      user.value = null
    }
  }

  return {
    user,
    loading,
    restoring,
    isAuthenticated,
    capabilities,
    isAdmin,
    displayName,
    can,
    login,
    restore,
    fetchMe,
    logout,
  }
})
