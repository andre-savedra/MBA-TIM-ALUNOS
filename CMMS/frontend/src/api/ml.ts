import { http } from './http'
import type { Paginated } from './types'

export type MlOrigin = 'history' | 'import'
export type MlDeployment = 'none' | 'background' | 'edge'
export type EdgeSystem = 'windows' | 'mac'

export interface MlVariable {
  name: string
  label: string
  group: string
  numeric: boolean
  count: number
}

export interface MlReading {
  t: string
  v: Record<string, number | string>
}

export interface MlDataset {
  source?: { id: string; topic: string }
  asset?: { id: string; name: string; code: string }
  readings: MlReading[]
  variables: MlVariable[]
  count: number
  range?: { start: string | null; end: string | null }
}

export interface MlScorePoint {
  t: string
  score: number
  anomaly: boolean
  marked: boolean
}

export interface MlMetrics {
  readings: number
  normal: number
  failures_marked: number
  failures_detected: number
  false_alarms: number
  false_alarm_rate: number
  threshold: number
  reason: string
  discarded: Array<{ name: string; reason: string }>
  warning: string
  period: { start: string | null; end: string | null }
  historical_orders: number
  scores: MlScorePoint[]
}

export interface MlModel {
  id: string
  name: string
  asset: string
  asset_name: string
  asset_code: string
  source: string | null
  source_topic: string | null
  origin: string
  variables: string[]
  metrics: MlMetrics
  failures_marked: string[]
  persistence: number
  max_gap_minutes: number
  deployment: MlDeployment
  edge: {
    broker_url: string
    topic: string
    api_key_prefix: string | null
    last_contact_at: string | null
    status: Record<string, unknown>
  }
  runtime: {
    last_score: number | null
    last_status: 'ok' | 'anomalia' | null
    last_reading_at: string | null
    consecutive: number
    evaluated: number
  }
  created_at: string
  updated_at: string
}

export interface MlEvent {
  id: string
  reading_at: string
  score: number
  threshold: number
  contributions: Array<{ variable: string; z: number; value: number }>
  origin: 'background' | 'edge'
  order: { id: string; number: number; status: string; status_display: string } | null
  order_created: boolean
  created_at: string
}

export interface MlDatasetParams {
  start?: string
  end?: string
}

export async function fetchDataset(
  sourceId: string,
  params: MlDatasetParams = {},
): Promise<MlDataset> {
  const { data } = await http.get<MlDataset>(`/ml/sources/${sourceId}/dataset/`, { params })
  return data
}

export async function importDataset(file: File): Promise<MlDataset> {
  const form = new FormData()
  form.append('file', file)
  const { data } = await http.post<MlDataset>('/ml/dataset/import/', form)
  return data
}

export interface MlModelPayload {
  name: string
  asset: string
  source: string | null
  origin: MlOrigin
  variables: string[]
  failures_marked: string[]
  persistence: number
  max_gap_minutes: number
  readings: Array<{ t: string; v: Record<string, number> }>
  start?: string
  end?: string
}

export async function createModel(payload: MlModelPayload): Promise<MlModel> {
  const { data } = await http.post<MlModel>('/ml/models/', payload)
  return data
}

export async function listModels(assetId: string): Promise<Paginated<MlModel>> {
  const { data } = await http.get<Paginated<MlModel>>('/ml/models/', {
    params: { asset: assetId },
  })
  return data
}

export async function getModel(id: string): Promise<MlModel> {
  const { data } = await http.get<MlModel>(`/ml/models/${id}/`)
  return data
}

export async function deleteModel(id: string): Promise<void> {
  await http.delete(`/ml/models/${id}/`)
}

export interface MlDeployPayload {
  deployment: MlDeployment
  persistence: number
  max_gap_minutes: number
  edge?: { broker_url: string; topic: string }
}

export async function deployModel(id: string, payload: MlDeployPayload): Promise<MlModel> {
  const { data } = await http.post<MlModel>(`/ml/models/${id}/deploy/`, payload)
  return data
}

export function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

export async function downloadEdgePackage(id: string, system: EdgeSystem): Promise<Blob> {
  const { data } = await http.post<Blob>(
    `/ml/models/${id}/edge-package/`,
    { system },
    { responseType: 'blob' },
  )
  saveBlob(data, `cmms-edge-${system}.zip`)
  return data
}

export interface MlEventsResponse {
  count: number
  results: MlEvent[]
}

export async function fetchEvents(modelId: string): Promise<MlEventsResponse> {
  const { data } = await http.get<MlEventsResponse>(`/ml/models/${modelId}/events/`)
  return data
}
