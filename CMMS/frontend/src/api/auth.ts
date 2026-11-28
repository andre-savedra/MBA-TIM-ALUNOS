import { api } from './client'
import type { User } from '@/types/models'

export interface LoginResponse {
  access: string
  user: User
}

export async function loginRequest(email: string, password: string): Promise<LoginResponse> {
  const { data } = await api.post<LoginResponse>('/auth/login/', { email, password })
  return data
}

export async function refreshRequest(): Promise<LoginResponse> {
  const { data } = await api.post<LoginResponse>('/auth/refresh/', {})
  return data
}

export async function logoutRequest(): Promise<void> {
  await api.post('/auth/logout/')
}

export async function meRequest(): Promise<User> {
  const { data } = await api.get<User>('/auth/me/')
  return data
}
