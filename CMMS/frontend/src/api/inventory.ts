import { api } from './client'
import type { AutocompleteAsset, AutocompleteLine, Asset, Department, PlantUnit, PlantUnitNode, ProductionLine, TreeNode } from '@/types/models'

export interface ListParams {
  search?: string
  plant_unit?: string
  department?: string
  line?: string
  page?: number
  page_size?: number
  is_archived?: boolean | string
}

export async function fetchTree(plantUnitId?: string): Promise<PlantUnitNode[]> {
  const { data } = await api.get<PlantUnitNode[]>('/inventory/tree/', {
    params: plantUnitId ? { plant_unit: plantUnitId } : undefined,
  })
  return data
}

export async function fetchPlantUnits(params: ListParams = {}): Promise<{ count: number; results: PlantUnit[] }> {
  const { data } = await api.get('/inventory/plant-units/', { params: { page_size: 200, ...params } })
  return data
}

export async function createPlantUnit(payload: { name: string; code: string }): Promise<PlantUnit> {
  const { data } = await api.post<PlantUnit>('/inventory/plant-units/', payload)
  return data
}

export async function fetchDepartments(params: ListParams = {}): Promise<{ count: number; results: Department[] }> {
  const { data } = await api.get('/inventory/departments/', { params: { page_size: 200, ...params } })
  return data
}

export async function createDepartment(payload: {
  plant_unit: string
  name: string
  code: string
}): Promise<Department> {
  const { data } = await api.post<Department>('/inventory/departments/', payload)
  return data
}

export async function fetchLines(params: ListParams = {}): Promise<{ count: number; results: ProductionLine[] }> {
  const { data } = await api.get('/inventory/lines/', { params: { page_size: 200, ...params } })
  return data
}

export async function createLine(payload: {
  department: string
  name: string
  code: string
}): Promise<ProductionLine> {
  const { data } = await api.post<ProductionLine>('/inventory/lines/', payload)
  return data
}

export async function fetchAssets(params: ListParams = {}): Promise<{ count: number; results: Asset[] }> {
  const { data } = await api.get('/inventory/assets/', { params: { page_size: 200, ...params } })
  return data
}

export async function getAsset(id: string): Promise<Asset> {
  const { data } = await api.get<Asset>(`/inventory/assets/${id}/`)
  return data
}

export async function uploadAssetPhoto(id: string, file: File): Promise<Asset> {
  const form = new FormData()
  form.append('photo', file)
  const { data } = await api.post<Asset>(`/inventory/assets/${id}/photo/`, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

export async function deleteAssetPhoto(id: string): Promise<void> {
  await api.delete(`/inventory/assets/${id}/photo/`)
}

export async function createAsset(payload: Partial<Asset> & { line: string; name: string; code: string }): Promise<Asset> {
  const { data } = await api.post<Asset>('/inventory/assets/', payload)
  return data
}

export async function updateAsset(id: string, payload: Partial<Asset>): Promise<Asset> {
  const { data } = await api.patch<Asset>(`/inventory/assets/${id}/`, payload)
  return data
}

export async function archiveAsset(id: string): Promise<Asset> {
  const { data } = await api.post<Asset>(`/inventory/assets/${id}/archive/`)
  return data
}

export async function unarchiveAsset(id: string): Promise<Asset> {
  const { data } = await api.post<Asset>(`/inventory/assets/${id}/unarchive/`)
  return data
}

export async function moveAsset(id: string, payload: { parent?: string | null; line?: string }): Promise<Asset> {
  const { data } = await api.post<Asset>(`/inventory/assets/${id}/move/`, payload)
  return data
}

export async function searchAssets(term: string): Promise<AutocompleteAsset[]> {
  const { data } = await api.get<AutocompleteAsset[]>('/inventory/assets/autocomplete/', { params: { q: term } })
  return data
}

export async function searchLines(term: string): Promise<AutocompleteLine[]> {
  const { data } = await api.get<AutocompleteLine[]>('/inventory/lines/autocomplete/', { params: { q: term } })
  return data
}

export async function fetchNodeOrders(
  nodeType: TreeNode['type'],
  nodeId: string,
  page = 1,
): Promise<{ count: number; results: import('@/types/models').Order[]; node: { id: string; name: string; type: string } }> {
  const { data } = await api.get(`/inventory/tree/${nodeType}/${nodeId}/orders/`, { params: { page } })
  return data
}
