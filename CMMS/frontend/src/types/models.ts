export type Role = 'admin' | 'manutencao' | 'operador' | 'analista_manutencao'

export type OrderStatus = 'solicitada' | 'aberta' | 'em_execucao' | 'encerrada' | 'cancelada'

export type Priority = 'baixa' | 'media' | 'alta' | 'critica'

export type DeadlineState = 'atrasada' | 'vencendo' | 'no_prazo' | 'sem_prazo' | 'fechada'

export interface User {
  id: number
  email: string
  first_name: string
  last_name: string
  full_name: string
  role: Role
  is_active: boolean
  capabilities: string[]
}

export interface Paginated<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface OrderSummary {
  total: number
  open: number
  overdue: number
  due_soon: number
  closed: number
  closed_period: number
}

export interface Order {
  id: number
  number: string
  title: string
  asset: string
  asset_name: string
  asset_code: string
  plant_unit: string
  plant_unit_name: string
  department_name: string
  line_name: string
  status: OrderStatus
  status_display: string
  priority: Priority
  priority_display: string
  assignee: number | null
  assignee_name: string | null
  due_date: string | null
  deadline_state: DeadlineState
  opened_at: string
  closed_at: string | null
}

export interface OrderEvent {
  id: number
  event_type: string
  from_status: string
  to_status: string
  actor_name: string | null
  message: string
  created_at: string
}

export interface OrderDetail extends Order {
  description: string
  requested_by_name: string | null
  started_at: string | null
  executed_service: string
  hours_worked: string | null
  materials: string
  cancellation_reason: string
  closed_late: boolean
  created_at: string
  updated_at: string
  events: OrderEvent[]
}

export interface OrderListResponse extends Paginated<Order> {
  summary: OrderSummary
}

export interface PlantUnit {
  id: string
  name: string
  code: string
  is_active: boolean
  departments_count?: number
}

export interface Department {
  id: string
  plant_unit: string
  plant_unit_name: string
  name: string
  code: string
  is_active: boolean
}

export interface ProductionLine {
  id: string
  department: string
  department_name: string
  plant_unit: string
  plant_unit_name: string
  name: string
  code: string
  is_active: boolean
}

export interface Asset {
  id: string
  line: string
  line_name: string
  department_name: string
  plant_unit: string
  plant_unit_name: string
  parent: string | null
  parent_name: string | null
  name: string
  code: string
  asset_type: string
  status: 'operando' | 'parado' | 'em_manutencao'
  status_display: string
  is_archived: boolean
  photo_url: string | null
  has_photo: boolean
  depth: number
  path: string
  full_path: string
  children_count: number
  created_at: string
  updated_at: string
}

export interface TreeNode {
  id: string
  name: string
  code: string
  type: 'plant_unit' | 'department' | 'line' | 'asset'
  status?: string
  depth?: number
  children?: TreeNode[]
}

export interface PlantUnitNode extends TreeNode {
  departments: DepartmentNode[]
}

export interface DepartmentNode extends TreeNode {
  lines: LineNode[]
}

export interface LineNode extends TreeNode {
  assets: TreeNode[]
}

export interface AutocompleteAsset {
  id: string
  code: string
  name: string
  label: string
  path_names: string
  line: string
  depth: number
}

export interface AutocompleteLine {
  id: string
  code: string
  name: string
  label: string
  department: string
  department_name: string
  plant_unit: string
  plant_unit_name: string
}

export interface TelemetrySource {
  id: number
  asset: string
  asset_name: string
  asset_code: string
  line_name: string
  plant_unit_name: string
  topic: string
  variables: string[]
  is_active: boolean
  offline_after_seconds: number
  last_message_at: string | null
  is_offline: boolean
  communication_status: string
  created_at: string
}

export interface TelemetryMessage {
  id: number
  topic: string
  payload: unknown
  raw_payload: string
  received_at: string
  status: 'accepted' | 'unlinked' | 'rejected'
  error: string
  flat: Record<string, unknown>
}

export interface TelemetryLatest {
  source: TelemetrySource
  latest_payload: unknown
  messages: TelemetryMessage[]
  server_time: string
}

export interface TelemetrySeries {
  variable: string
  start?: string
  end?: string
  numeric_variables: string[]
  points: { timestamp: string; value: number | null }[]
}

export interface PowerBiReport {
  id: number
  name: string
  workspace_id: string
  report_id: string
  allowed_roles: Role[]
  is_active: boolean
}

export interface PowerBiEmbed {
  embed_url: string
  embed_token: string
  expiration: string
  report_id: string
  workspace_id: string
}

export interface ApiKeyRecord {
  id: number
  name: string
  prefix: string
  scopes: string[]
  service_user: number
  service_user_email: string
  expires_at: string | null
  revoked_at: string | null
  last_used_at: string | null
  created_at: string
  status: 'active' | 'revoked' | 'expired'
}

export interface McpSettings {
  enabled: boolean
  write_enabled: boolean
  service_user: number | null
  service_user_name: string | null
  service_user_email: string | null
  updated_at: string
}

export interface MqttSettings {
  enabled: boolean
  broker_url: string
  username: string
  has_password: boolean
  topic_filter: string
  qos: number
  connection_status: 'desabilitado' | 'conectando' | 'conectado' | 'erro'
  last_error: string
  last_connected_at: string | null
  last_message_at: string | null
  updated_at: string
}
