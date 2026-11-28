import { api } from './client'
import type { PowerBiEmbed, PowerBiReport, Role } from '@/types/models'

export async function listReports(): Promise<{ count: number; results: PowerBiReport[] }> {
  const { data } = await api.get('/powerbi/reports/', { params: { page_size: 100 } })
  return data
}

export async function createReport(payload: {
  name: string
  workspace_id: string
  report_id: string
  allowed_roles: Role[]
  is_active?: boolean
}): Promise<PowerBiReport> {
  const { data } = await api.post<PowerBiReport>('/powerbi/reports/', payload)
  return data
}

export async function updateReport(id: number, payload: Partial<PowerBiReport>): Promise<PowerBiReport> {
  const { data } = await api.patch<PowerBiReport>(`/powerbi/reports/${id}/`, payload)
  return data
}

export async function deleteReport(id: number): Promise<void> {
  await api.delete(`/powerbi/reports/${id}/`)
}

export async function embedToken(id: number): Promise<PowerBiEmbed> {
  const { data } = await api.post<PowerBiEmbed>(`/powerbi/reports/${id}/embed-token/`)
  return data
}
