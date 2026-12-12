import type { TelemetrySource } from '@/api/types'

export interface MlAssetOption {
  label: string
  value: string
  name: string
  code: string
  source: TelemetrySource
}
