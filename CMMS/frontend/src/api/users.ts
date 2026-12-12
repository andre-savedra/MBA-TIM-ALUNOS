import { http } from './http'
import type { Paginated, Role, User } from './types'

export interface DirectoryUser {
  id: string
  email: string
  display_name: string
  role: Role
}

export async function listUsers(): Promise<Paginated<User>> {
  const { data } = await http.get<Paginated<User>>('/accounts/users/', {
    params: { page_size: 200 },
  })
  return data
}

export async function createUser(payload: {
  email: string
  first_name: string
  last_name?: string
  role: Role
  password: string
  is_service_account?: boolean
}): Promise<User> {
  const { data } = await http.post<User>('/accounts/users/', payload)
  return data
}

export async function updateUser(
  id: string,
  payload: Partial<{
    email: string
    first_name: string
    last_name: string
    role: Role
    is_active: boolean
    is_service_account: boolean
  }>,
): Promise<User> {
  const { data } = await http.patch<User>(`/accounts/users/${id}/`, payload)
  return data
}

export async function deactivateUser(id: string): Promise<User> {
  const { data } = await http.post<User>(`/accounts/users/${id}/deactivate/`)
  return data
}

export async function resetPassword(id: string, password: string): Promise<void> {
  await http.post(`/accounts/users/${id}/reset-password/`, { password })
}

export async function fetchDirectory(): Promise<DirectoryUser[]> {
  const { data } = await http.get<DirectoryUser[]>('/accounts/directory/')
  return data
}
