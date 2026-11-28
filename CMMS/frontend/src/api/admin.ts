import { api } from './client'
import type { ApiKeyRecord, McpSettings, MqttSettings, Role, User } from '@/types/models'

export interface UserPayload {
  email?: string
  first_name?: string
  last_name?: string
  role?: Role
  password?: string
  is_active?: boolean
}

export async function listUsers(params: {
  search?: string
  role?: string
  page?: number
} = {}): Promise<{ count: number; results: User[] }> {
  const { data } = await api.get('/users/', { params: { page_size: 100, ...params } })
  return data
}

export interface AssignableUser {
  id: number
  email: string
  full_name: string
  role: Role
}

export async function listAssignableUsers(): Promise<AssignableUser[]> {
  const { data } = await api.get<AssignableUser[]>('/users/assignable/')
  return data
}

export async function createUser(payload: UserPayload): Promise<User> {
  const { data } = await api.post<User>('/users/', payload)
  return data
}

export async function updateUser(id: number, payload: UserPayload): Promise<User> {
  const { data } = await api.patch<User>(`/users/${id}/`, payload)
  return data
}

export async function deactivateUser(id: number): Promise<void> {
  await api.delete(`/users/${id}/`)
}

export async function activateUser(id: number): Promise<User> {
  const { data } = await api.post<User>(`/users/${id}/activate/`)
  return data
}

export async function setUserPassword(id: number, new_password: string): Promise<void> {
  await api.post(`/users/${id}/set-password/`, { new_password })
}

export interface ApiKeyPayload {
  name: string
  service_user: number
  scopes: string[]
  expires_at?: string | null
}

export interface ApiKeyCreated extends ApiKeyRecord {
  key: string
  warning: string
}

export async function listApiKeys(): Promise<{ count: number; results: ApiKeyRecord[] }> {
  const { data } = await api.get('/api-keys/', { params: { page_size: 100 } })
  return data
}

export async function createApiKey(payload: ApiKeyPayload): Promise<ApiKeyCreated> {
  const { data } = await api.post<ApiKeyCreated>('/api-keys/', payload)
  return data
}

export async function revokeApiKey(id: number): Promise<ApiKeyRecord> {
  const { data } = await api.post<ApiKeyRecord>(`/api-keys/${id}/revoke/`)
  return data
}

export async function listScopes(): Promise<{ value: string; label: string }[]> {
  const { data } = await api.get('/api-keys/scopes/')
  return data
}

export async function getMcpSettings(): Promise<McpSettings> {
  const { data } = await api.get<McpSettings>('/mcp/settings/')
  return data
}

export async function updateMcpSettings(payload: Partial<McpSettings>): Promise<McpSettings> {
  const { data } = await api.patch<McpSettings>('/mcp/settings/', payload)
  return data
}

export async function listMcpAudit(params: { tool?: string; success?: string; page?: number } = {}) {
  const { data } = await api.get('/mcp/audit/', { params: { page_size: 50, ...params } })
  return data as {
    count: number
    results: {
      id: number
      tool: string
      params: Record<string, unknown>
      service_user_email: string | null
      success: boolean
      detail: string
      created_at: string
    }[]
  }
}

export async function listMcpTools(): Promise<{ name: string; description: string }[]> {
  const { data } = await api.get('/mcp/tools/')
  return data
}

export interface MqttSettingsPayload {
  enabled?: boolean
  broker_url?: string
  username?: string
  password?: string
  topic_filter?: string
  qos?: number
}

export async function getMqttSettings(): Promise<MqttSettings> {
  const { data } = await api.get<MqttSettings>('/mqtt/settings/')
  return data
}

export async function updateMqttSettings(payload: MqttSettingsPayload): Promise<MqttSettings> {
  const { data } = await api.patch<MqttSettings>('/mqtt/settings/', payload)
  return data
}
