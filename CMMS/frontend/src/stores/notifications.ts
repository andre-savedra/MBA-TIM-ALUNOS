import { ref } from 'vue'
import { defineStore } from 'pinia'

export type Severity = 'success' | 'info' | 'warn' | 'error'

export interface AppNotification {
  id: number
  severity: Severity
  summary: string
  detail?: string
  life?: number
}

let sequence = 1

export const useNotificationsStore = defineStore('notifications', () => {
  const items = ref<AppNotification[]>([])

  function notify(
    severity: Severity,
    summary: string,
    detail?: string,
    life = 4000,
  ): AppNotification {
    const item = { id: sequence++, severity, summary, detail, life }
    items.value.push(item)
    return item
  }

  function success(summary: string, detail?: string): void {
    notify('success', summary, detail)
  }

  function error(summary: string, detail?: string): void {
    notify('error', summary, detail, 6000)
  }

  function warning(summary: string, detail?: string): void {
    notify('warn', summary, detail)
  }

  function info(summary: string, detail?: string): void {
    notify('info', summary, detail)
  }

  function remove(id: number): void {
    items.value = items.value.filter((item) => item.id !== id)
  }

  return { items, notify, success, error, warning, info, remove }
})
