import { api } from './client'
import type { TelemetryLatest, TelemetryMessage, TelemetrySeries, TelemetrySource } from '@/types/models'

export interface TelemetryListParams {
  communication?: 'online' | 'offline'
  asset?: string
  search?: string
  page?: number
  page_size?: number
}

export async function listSources(
  params: TelemetryListParams = {},
): Promise<{ count: number; results: TelemetrySource[] }> {
  const { data } = await api.get('/telemetry/sources/', { params: { page_size: 100, ...params } })
  return data
}

export async function createSource(payload: {
  asset: string
  topic: string
  variables: string[]
  offline_after_seconds?: number
}): Promise<TelemetrySource> {
  const { data } = await api.post<TelemetrySource>('/telemetry/sources/', payload)
  return data
}

export async function latest(sourceId: number, since?: string): Promise<TelemetryLatest> {
  const { data } = await api.get<TelemetryLatest>(`/telemetry/sources/${sourceId}/latest/`, {
    params: since ? { since } : undefined,
  })
  return data
}

export async function messages(
  sourceId: number,
  params: { start?: string; end?: string; page?: number; page_size?: number } = {},
): Promise<{ count: number; results: TelemetryMessage[]; range: { start: string | null; end: string | null } }> {
  const { data } = await api.get(`/telemetry/sources/${sourceId}/messages/`, { params })
  return data
}

export async function series(
  sourceId: number,
  params: { variable: string; start?: string; end?: string },
): Promise<TelemetrySeries> {
  const { data } = await api.get<TelemetrySeries>(`/telemetry/sources/${sourceId}/series/`, { params })
  return data
}

export async function exportTelemetry(
  sourceId: number,
  params: { start?: string; end?: string } = {},
): Promise<Blob> {
  const { data } = await api.get(`/telemetry/sources/${sourceId}/export/`, {
    params,
    responseType: 'blob',
  })
  return data as Blob
}
