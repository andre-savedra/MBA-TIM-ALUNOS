import { http } from './http'
import type {
  Asset,
  AutocompleteItem,
  InventoryTreeNode,
  Order,
  Paginated,
  PlantUnit,
  ProductionLine,
  Department,
  NodeKind,
} from './types'

export async function fetchTree(includeArchived = false): Promise<InventoryTreeNode[]> {
  const { data } = await http.get<{ tree: InventoryTreeNode[] }>('/inventory/tree/', {
    params: includeArchived ? { include_archived: 'true' } : {},
  })
  return data.tree
}

export async function autocompleteAssets(q: string): Promise<AutocompleteItem[]> {
  if (q.trim().length < 3) return []
  const { data } = await http.get<AutocompleteItem[]>('/inventory/assets/autocomplete/', {
    params: { q },
  })
  return data
}

export async function autocompleteLines(q: string): Promise<AutocompleteItem[]> {
  if (q.trim().length < 3) return []
  const { data } = await http.get<AutocompleteItem[]>('/inventory/lines/autocomplete/', {
    params: { q },
  })
  return data
}

export async function fetchNodeOrders(
  kind: NodeKind,
  id: string,
): Promise<{ orders: Order[]; orders_count: number; empty: boolean; empty_message: string }> {
  const { data } = await http.get(`/inventory/nodes/${kind}/${id}/`)
  return data
}

export interface NodePayload {
  name: string
  code: string
  address?: string
  plant_unit?: string
  department?: string
  line?: string
  parent?: string | null
  asset_type?: string
  operational_status?: string
}

const endpoints: Record<string, string> = {
  plant_unit: '/inventory/plant-units/',
  department: '/inventory/departments/',
  line: '/inventory/lines/',
  asset: '/inventory/assets/',
}

export async function createNode(kind: NodeKind, payload: NodePayload): Promise<unknown> {
  const { data } = await http.post(endpoints[kind], payload)
  return data
}

export async function updateNode(
  kind: NodeKind,
  id: string,
  payload: Partial<NodePayload>,
): Promise<unknown> {
  const { data } = await http.patch(`${endpoints[kind]}${id}/`, payload)
  return data
}

export async function deleteNode(kind: NodeKind, id: string): Promise<void> {
  await http.delete(`${endpoints[kind]}${id}/`)
}

export async function archiveNode(kind: NodeKind, id: string): Promise<void> {
  await http.post(`${endpoints[kind]}${id}/archive/`)
}

export async function fetchAsset(id: string): Promise<Asset> {
  const { data } = await http.get<Asset>(`/inventory/assets/${id}/`)
  return data
}

export async function fetchLine(id: string): Promise<ProductionLine> {
  const { data } = await http.get<ProductionLine>(`/inventory/lines/${id}/`)
  return data
}

export async function listPlantUnits(): Promise<Paginated<PlantUnit>> {
  const { data } = await http.get<Paginated<PlantUnit>>('/inventory/plant-units/', {
    params: { page_size: 200 },
  })
  return data
}

export async function listDepartments(plantUnit?: string): Promise<Paginated<Department>> {
  const { data } = await http.get<Paginated<Department>>('/inventory/departments/', {
    params: { page_size: 200, ...(plantUnit ? { plant_unit: plantUnit } : {}) },
  })
  return data
}

export async function listLines(department?: string): Promise<Paginated<ProductionLine>> {
  const { data } = await http.get<Paginated<ProductionLine>>('/inventory/lines/', {
    params: { page_size: 200, ...(department ? { department } : {}) },
  })
  return data
}

export async function listAssets(params: Record<string, string> = {}): Promise<Paginated<Asset>> {
  const { data } = await http.get<Paginated<Asset>>('/inventory/assets/', {
    params: { page_size: 200, ...params },
  })
  return data
}
