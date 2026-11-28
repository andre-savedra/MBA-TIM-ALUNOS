import { api } from './client'
import type { OrderDetail, OrderListResponse, OrderSummary } from '@/types/models'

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
  closed_from?: string
  closed_to?: string
  search?: string
  ordering?: string
  page?: number
  page_size?: number
}

export interface SummaryResponse extends OrderListResponse {
  summary: OrderSummary
}

export async function listOrders(params: OrderFilters): Promise<SummaryResponse> {
  const { data } = await api.get<SummaryResponse>('/orders/', { params })
  return data
}

export async function getOrder(id: number | string): Promise<OrderDetail> {
  const { data } = await api.get<OrderDetail>(`/orders/${id}/`)
  return data
}

export async function createOrder(payload: {
  asset: string
  title: string
  description: string
  priority: string
  due_date?: string | null
}): Promise<OrderDetail> {
  const { data } = await api.post<OrderDetail>('/orders/', payload)
  return data
}

export async function approveOrder(id: number, payload: { due_date?: string; priority?: string } = {}) {
  const { data } = await api.post<OrderDetail>(`/orders/${id}/approve/`, payload)
  return data
}

export async function startOrder(id: number) {
  const { data } = await api.post<OrderDetail>(`/orders/${id}/start/`)
  return data
}

export async function closeOrder(
  id: number,
  payload: { executed_service: string; hours_worked?: number | null; materials?: string },
) {
  const { data } = await api.post<OrderDetail>(`/orders/${id}/close/`, payload)
  return data
}

export async function cancelOrder(id: number, reason: string) {
  const { data } = await api.post<OrderDetail>(`/orders/${id}/cancel/`, { reason })
  return data
}

export async function reopenOrder(id: number, due_date?: string) {
  const { data } = await api.post<OrderDetail>(`/orders/${id}/reopen/`, { due_date })
  return data
}

export async function assignOrder(id: number, assignee: number | null) {
  const { data } = await api.post<OrderDetail>(`/orders/${id}/assign/`, { assignee })
  return data
}

export async function claimOrder(id: number) {
  const { data } = await api.post<OrderDetail>(`/orders/${id}/claim/`)
  return data
}

export async function downloadOrdersCsv(params: OrderFilters): Promise<Blob> {
  const { data } = await api.get('/orders/export/', {
    params,
    responseType: 'blob',
  })
  return data as Blob
}
