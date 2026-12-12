import { http, setAccessToken } from './http'
import type { AuthResponse, User } from './types'

export async function login(email: string, password: string): Promise<AuthResponse> {
  const { data } = await http.post<AuthResponse>('/auth/jwt/create/', { email, password })
  setAccessToken(data.access)
  return data
}

export async function fetchMe(): Promise<User & { permissions: string[] }> {
  const { data } = await http.get<User & { permissions: string[] }>('/accounts/me/')
  return data
}

export async function logoutRequest(): Promise<void> {
  await http.post('/auth/jwt/logout/')
}

export async function changePassword(
  current_password: string,
  new_password: string,
): Promise<void> {
  await http.post('/accounts/change-password/', { current_password, new_password })
}
