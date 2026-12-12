import type { MlDataset, MlReading, MlVariable } from '@/api/ml'

export function toNumber(value: number | string | null | undefined): number | null {
  if (typeof value === 'number') return Number.isFinite(value) ? value : null
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value)
    return Number.isFinite(parsed) ? parsed : null
  }
  return null
}

export function seriesFor(readings: MlReading[], variable: string): Array<number | null> {
  return readings.map((reading) => toNumber(reading.v[variable]))
}

export function meanStd(values: number[]): { mean: number; std: number } {
  if (values.length === 0) return { mean: 0, std: 0 }
  const mean = values.reduce((total, value) => total + value, 0) / values.length
  const variance =
    values.reduce((total, value) => total + (value - mean) ** 2, 0) / values.length
  return { mean, std: Math.sqrt(variance) }
}

export function zSeries(readings: MlReading[], variable: string): Array<number | null> {
  const values = seriesFor(readings, variable)
  const numeric = values.filter((value): value is number => value !== null)
  const { mean, std } = meanStd(numeric)
  if (std === 0) {
    return values.map((value) => (value === null ? null : 0))
  }
  return values.map((value) => (value === null ? null : (value - mean) / std))
}

export function groupedNumericVariables(
  variables: MlVariable[],
): Array<{ name: string; items: MlVariable[] }> {
  const groups = new Map<string, MlVariable[]>()
  for (const variable of variables) {
    if (!variable.numeric) continue
    const key = variable.group || 'Outros'
    const items = groups.get(key) ?? []
    items.push(variable)
    groups.set(key, items)
  }
  return [...groups.entries()].map(([name, items]) => ({ name, items }))
}

export function defaultSelectedVariables(variables: MlVariable[]): string[] {
  return variables
    .filter((variable) => {
      if (!variable.numeric) return false
      const label = variable.label.toLowerCase()
      const name = variable.name.toLowerCase()
      return (
        label.includes('temperat') ||
        label.includes('vibra') ||
        name.includes('temperature') ||
        name.includes('vib')
      )
    })
    .map((variable) => variable.name)
}

export function variableLabel(dataset: MlDataset | null, name: string): string {
  return dataset?.variables.find((item) => item.name === name)?.label ?? name
}

export function formatTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleTimeString('pt-BR', { hour12: false })
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleString('pt-BR')
}

export function sortIso(values: string[]): string[] {
  return [...values].sort((left, right) => new Date(left).getTime() - new Date(right).getTime())
}

export function localDateString(offsetDays = 0): string {
  const date = new Date()
  date.setDate(date.getDate() + offsetDays)
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

export function dateInputToIso(value: string, endOfDay = false): string | undefined {
  if (!value) return undefined
  const date = new Date(`${value}T${endOfDay ? '23:59:59' : '00:00:00'}`)
  if (Number.isNaN(date.getTime())) return undefined
  return date.toISOString()
}
