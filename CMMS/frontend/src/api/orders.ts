import { http } from './http'
import type { Order, OrderListResponse, OrderSummary } from './types'

export interface OrderFilters {
  plant_unit?: string
  department?: string
  line?: string
  asset?: string
  status?: string
  priority?: string
  assignee?: string
  due_from?: string
  due_to?: string
  search?: string
  page?: number
  page_size?: number
  ordering?: string
}

export async function listOrders(params: OrderFilters): Promise<OrderListResponse> {
  const { data } = await http.get<OrderListResponse>('/orders/', { params })
  return data
}

export async function getOrder(id: string): Promise<Order> {
  const { data } = await http.get<Order>(`/orders/${id}/`)
  return data
}

export interface CreateOrderPayload {
  asset: string
  description: string
  priority: string
  due_date?: string | null
  status?: 'solicitada' | 'aberta'
}

export async function createOrder(payload: CreateOrderPayload): Promise<Order> {
  const { data } = await http.post<Order>('/orders/', payload)
  return data
}

export type OrderAction = 'approve' | 'start' | 'close' | 'cancel' | 'reopen' | 'assign'

export async function orderAction(
  id: string,
  action: OrderAction,
  payload: Record<string, unknown> = {},
): Promise<Order> {
  const { data } = await http.post<Order>(`/orders/${id}/${action}/`, payload)
  return data
}

export async function updateOrder(
  id: string,
  payload: Record<string, unknown>,
): Promise<Order> {
  const { data } = await http.patch<Order>(`/orders/${id}/`, payload)
  return data
}

export async function getSummary(params: OrderFilters): Promise<OrderSummary> {
  const { data } = await http.get<OrderSummary>('/orders/summary/', { params })
  return data
}

export async function exportOrders(params: OrderFilters): Promise<Blob> {
  const { data } = await http.get<Blob>('/orders/export/', {
    params,
    responseType: 'blob',
  })
  return data
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}
