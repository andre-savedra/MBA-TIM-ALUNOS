import { http } from './http'
import type {
  EmbedToken,
  McpAudit,
  McpSettings,
  MqttBrokerStatus,
  PowerBiReport,
} from './types'

export async function listReports(): Promise<PowerBiReport[]> {
  const { data } = await http.get<{ count: number; results: PowerBiReport[] }>(
    '/powerbi/reports/',
  )
  return data.results
}

export async function getReport(id: string): Promise<PowerBiReport> {
  const { data } = await http.get<PowerBiReport>(`/powerbi/reports/${id}/`)
  return data
}

export async function listAllReports(): Promise<PowerBiReport[]> {
  const { data } = await http.get<{ count: number; results: PowerBiReport[] }>(
    '/powerbi/reports/',
  )
  return data.results
}

export async function createReport(payload: {
  name: string
  workspace_id: string
  report_id: string
  authorized_roles: string[]
  is_active?: boolean
}): Promise<PowerBiReport> {
  const { data } = await http.post<PowerBiReport>('/powerbi/reports/', payload)
  return data
}

export async function updateReport(
  id: string,
  payload: Partial<{
    name: string
    workspace_id: string
    report_id: string
    authorized_roles: string[]
    is_active: boolean
  }>,
): Promise<PowerBiReport> {
  const { data } = await http.patch<PowerBiReport>(`/powerbi/reports/${id}/`, payload)
  return data
}

export async function deleteReport(id: string): Promise<void> {
  await http.delete(`/powerbi/reports/${id}/`)
}

export async function getEmbedToken(
  id: string,
): Promise<{ status: number; data: EmbedToken & { detail?: string; embed_url?: string } }> {
  const response = await http.post<EmbedToken & { detail?: string; embed_url?: string }>(
    `/powerbi/reports/${id}/embed-token/`,
    {},
    { validateStatus: (status) => status < 600 },
  )
  return { status: response.status, data: response.data }
}

export async function getMcpSettings(): Promise<McpSettings> {
  const { data } = await http.get<McpSettings>('/integrations/mcp/settings/')
  return data
}

export async function updateMcpSettings(
  payload: Partial<{ enabled: boolean; write_enabled: boolean; service_user: string | null }>,
): Promise<McpSettings> {
  const { data } = await http.patch<McpSettings>('/integrations/mcp/settings/', payload)
  return data
}

export async function listMcpAudit(filters: {
  tool?: string
  result?: string
}): Promise<{ count: number; results: McpAudit[] }> {
  const { data } = await http.get<{ count: number; results: McpAudit[] }>(
    '/integrations/mcp/audit/',
    { params: filters },
  )
  return data
}


export async function getMqttStatus(): Promise<MqttBrokerStatus> {
  const { data } = await http.get<MqttBrokerStatus>('/integrations/mqtt/status/')
  return data
}

export async function getMqttSettings(): Promise<MqttBrokerStatus> {
  const { data } = await http.get<MqttBrokerStatus>('/integrations/mqtt/settings/')
  return data
}

export interface MqttSettingsPayload {
  enabled?: boolean
  url?: string
  username?: string
  password?: string
  clear_password?: boolean
  client_id?: string
  keepalive?: number
  qos?: number
  extra_topics?: string[]
  verify_tls?: boolean
}

export async function updateMqttSettings(
  payload: MqttSettingsPayload,
): Promise<MqttBrokerStatus> {
  const { data } = await http.patch<MqttBrokerStatus>(
    '/integrations/mqtt/settings/',
    payload,
  )
  return data
}

export async function testMqttConnection(): Promise<{ detail: string; worker_running: boolean }> {
  const { data } = await http.post<{ detail: string; worker_running: boolean }>(
    '/integrations/mqtt/test/',
  )
  return data
}
