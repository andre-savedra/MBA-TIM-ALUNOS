import { http } from './http'
import type { MlDataset, MlEvent, MlModel, MlReading, Paginated } from './types'

export async function fetchSourceDataset(
  sourceId: string,
  params: { start?: string; end?: string } = {},
): Promise<MlDataset> {
  const { data } = await http.get<MlDataset>(`/ml/sources/${sourceId}/dataset/`, { params })
  return data
}

export async function importDataset(file: File): Promise<MlDataset> {
  const form = new FormData()
  form.append('file', file)
  const { data } = await http.post<MlDataset>('/ml/dataset/import/', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 120000,
  })
  return data
}

export interface TrainPayload {
  name: string
  asset: string
  source: string | null
  data_origin: 'historico' | 'importado'
  variables: string[]
  failures: string[]
  persistence: number
  readings: MlReading[]
}

export async function trainModel(payload: TrainPayload): Promise<MlModel> {
  const { data } = await http.post<MlModel>('/ml/models/', payload, { timeout: 120000 })
  return data
}

export async function listModels(params: { asset?: string; source?: string }): Promise<MlModel[]> {
  const { data } = await http.get<Paginated<MlModel> | MlModel[]>('/ml/models/', {
    params: { ...params, page_size: 50 },
  })
  return Array.isArray(data) ? data : data.results
}

export async function fetchModel(id: string): Promise<MlModel> {
  const { data } = await http.get<MlModel>(`/ml/models/${id}/`)
  return data
}

export async function fetchModelEvents(id: string): Promise<MlEvent[]> {
  const { data } = await http.get<MlEvent[]>(`/ml/models/${id}/events/`)
  return data
}

export async function deployModel(
  id: string,
  payload: {
    deployment: 'none' | 'background' | 'edge'
    persistence?: number
    edge_broker_url?: string
    edge_topic?: string
  },
): Promise<MlModel> {
  const { data } = await http.post<MlModel>(`/ml/models/${id}/deploy/`, payload)
  return data
}

export async function downloadEdgePackage(id: string, system: 'windows' | 'mac'): Promise<void> {
  const response = await http.post<Blob>(
    `/ml/models/${id}/edge-package/`,
    { system },
    { responseType: 'blob', timeout: 120000 },
  )
  const url = URL.createObjectURL(response.data)
  const link = document.createElement('a')
  link.href = url
  link.download = `cmms-edge-${system}.zip`
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

export async function deleteModel(id: string): Promise<void> {
  await http.delete(`/ml/models/${id}/`)
}
