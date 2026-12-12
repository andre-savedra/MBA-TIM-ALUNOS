import { http } from './http'
import type {
  Paginated,
  SeriesResponse,
  TelemetryGrouped,
  TelemetryMessage,
  TelemetrySource,
} from './types'

export async function fetchSourcesGrouped(): Promise<TelemetryGrouped> {
  const { data } = await http.get<TelemetryGrouped>('/telemetry/sources/', {
    params: { grouped: 'true' },
  })
  return data
}

export async function fetchSource(id: string): Promise<TelemetrySource> {
  const { data } = await http.get<TelemetrySource>(`/telemetry/sources/${id}/`)
  return data
}

export interface LatestResponse {
  source: string
  asset: string
  connected: boolean
  last_received_at: string | null
  has_recent_data: boolean
  messages: TelemetryMessage[]
  latest_payload: Record<string, unknown> | null
  count: number
}

export async function fetchLatest(id: string, since?: string): Promise<LatestResponse> {
  const { data } = await http.get<LatestResponse>(`/telemetry/sources/${id}/latest/`, {
    params: since ? { since } : {},
  })
  return data
}

export interface HistoryResponse {
  count: number
  page: number
  page_size: number
  results: TelemetryMessage[]
  empty: boolean
  empty_message: string
}

export async function fetchHistory(
  id: string,
  params: { start?: string; end?: string; page?: number; page_size?: number },
): Promise<HistoryResponse> {
  const { data } = await http.get<HistoryResponse>(`/telemetry/sources/${id}/messages/`, {
    params,
  })
  return data
}

export interface VariablesResponse {
  variables: Array<{ name: string; numeric: boolean; count: number }>
}

export async function fetchVariables(
  id: string,
  params: { start?: string; end?: string } = {},
): Promise<VariablesResponse> {
  const { data } = await http.get<VariablesResponse>(`/telemetry/sources/${id}/variables/`, {
    params,
  })
  return data
}

export async function fetchSeries(
  id: string,
  variable: string,
  params: { start?: string; end?: string } = {},
): Promise<SeriesResponse> {
  const { data } = await http.get<SeriesResponse>(`/telemetry/sources/${id}/series/`, {
    params: { variable, ...params },
  })
  return data
}

export type { Paginated }


export interface TelemetrySourcePayload {
  asset: string
  topic: string
  expected_variables: string[]
  inactivity_limit_minutes: number
  is_active: boolean
  description: string
}

export async function listSourcesForAsset(assetId: string): Promise<TelemetrySource[]> {
  const { data } = await http.get<Paginated<TelemetrySource>>('/telemetry/sources/', {
    params: { asset: assetId, include_inactive: 'true', page_size: 10 },
  })
  return data.results
}

export async function createTelemetrySource(
  payload: TelemetrySourcePayload,
): Promise<TelemetrySource> {
  const { data } = await http.post<TelemetrySource>('/telemetry/sources/', payload)
  return data
}

export async function updateTelemetrySource(
  id: string,
  payload: Partial<TelemetrySourcePayload>,
): Promise<TelemetrySource> {
  const { data } = await http.patch<TelemetrySource>(`/telemetry/sources/${id}/`, payload)
  return data
}
