import { http } from './http'
import type { ApiKey, ApiScope, Paginated } from './types'

export async function listApiKeys(): Promise<Paginated<ApiKey>> {
  const { data } = await http.get<Paginated<ApiKey>>('/api-keys/', { params: { page_size: 100 } })
  return data
}

export async function listScopes(): Promise<ApiScope[]> {
  const { data } = await http.get<ApiScope[]>('/api-keys/scopes/')
  return data
}

export async function createApiKey(payload: {
  name: string
  service_user: string
  scopes: string[]
  expires_at?: string | null
}): Promise<ApiKey> {
  const { data } = await http.post<ApiKey>('/api-keys/', payload)
  return data
}

export async function revokeApiKey(id: string): Promise<ApiKey> {
  const { data } = await http.post<ApiKey>(`/api-keys/${id}/revoke/`)
  return data
}
