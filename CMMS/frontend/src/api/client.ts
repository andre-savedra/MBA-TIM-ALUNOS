import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios'

import { tokenStore } from './token'

const baseURL = import.meta.env.VITE_API_BASE_URL || '/api/v1'

export const api = axios.create({
  baseURL,
  withCredentials: true,
  headers: { 'Content-Type': 'application/json' },
})

api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = tokenStore.get()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

interface RetriableConfig extends InternalAxiosRequestConfig {
  __isRetry?: boolean
}

let refreshPromise: Promise<string | null> | null = null

async function refreshAccessToken(): Promise<string | null> {
  const response = await axios.post(
    `${baseURL}/auth/refresh/`,
    {},
    { withCredentials: true },
  )
  const token = response.data?.access as string | undefined
  tokenStore.set(token ?? null)
  return token ?? null
}

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as RetriableConfig | undefined
    const isAuthCall = original?.url?.includes('/auth/') ?? false

    if (error.response?.status === 401 && original && !original.__isRetry && !isAuthCall) {
      original.__isRetry = true
      try {
        refreshPromise = refreshPromise ?? refreshAccessToken()
        const token = await refreshPromise
        refreshPromise = null
        if (token) {
          original.headers.Authorization = `Bearer ${token}`
          return api.request(original)
        }
      } catch {
        refreshPromise = null
        tokenStore.set(null)
      }
    }
    return Promise.reject(error)
  },
)

export function errorMessage(error: unknown, fallback = 'Não foi possível concluir a operação.'): string {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as Record<string, unknown> | undefined
    if (data) {
      if (typeof data.detail === 'string') return data.detail
      if (Array.isArray(data.detail)) return data.detail.join(' ')
      const firstKey = Object.keys(data)[0]
      const value = firstKey ? data[firstKey] : undefined
      if (typeof value === 'string') return value
      if (Array.isArray(value)) return value.join(' ')
    }
    if (error.message) return error.message
  }
  return fallback
}
