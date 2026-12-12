import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios'

export const API_BASE = '/api/v1'

let accessToken: string | null = null
let refreshPromise: Promise<string> | null = null

interface RetriableConfig extends InternalAxiosRequestConfig {
  _isRetry?: boolean
}

export function setAccessToken(token: string | null): void {
  accessToken = token
}

export function getAccessToken(): string | null {
  return accessToken
}

export function clearAccessToken(): void {
  accessToken = null
}

export const http = axios.create({
  baseURL: API_BASE,
  withCredentials: true,
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
})

export const refreshClient = axios.create({
  baseURL: API_BASE,
  withCredentials: true,
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
})

export async function refreshAccessToken(): Promise<string> {
  if (!refreshPromise) {
    refreshPromise = refreshClient
      .post<{ access: string }>('/auth/jwt/refresh/')
      .then((response) => {
        accessToken = response.data.access
        return response.data.access
      })
      .finally(() => {
        refreshPromise = null
      })
  }
  return refreshPromise
}

function isAuthEndpoint(url = ''): boolean {
  return (
    url.includes('/auth/jwt/create/') ||
    url.includes('/auth/jwt/refresh/') ||
    url.includes('/auth/jwt/logout/')
  )
}

http.interceptors.request.use((config) => {
  if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`
  }
  return config
})

http.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const config = error.config as RetriableConfig | undefined
    if (
      error.response?.status === 401 &&
      config &&
      !config._isRetry &&
      !isAuthEndpoint(config.url)
    ) {
      config._isRetry = true
      try {
        const token = await refreshAccessToken()
        config.headers.Authorization = `Bearer ${token}`
        return http(config)
      } catch {
        accessToken = null
        if (typeof window !== 'undefined') {
          window.dispatchEvent(new CustomEvent('cmms:session-expired'))
        }
      }
    }
    return Promise.reject(error)
  },
)

export function apiErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data as Record<string, unknown> | undefined
    if (data) {
      if (typeof data.detail === 'string') return data.detail
      const first = Object.entries(data)[0]
      if (first) {
        const [field, value] = first
        const message = Array.isArray(value) ? value.join(' ') : String(value)
        return field === 'non_field_errors' ? message : `${field}: ${message}`
      }
    }
    if (error.code === 'ECONNABORTED') return 'A requisição demorou demais. Tente novamente.'
    if (!error.response) return 'Não foi possível conectar ao servidor.'
  }
  if (error instanceof Error) return error.message
  return 'Erro inesperado.'
}
