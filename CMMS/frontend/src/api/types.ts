export type Role = 'admin' | 'manutencao' | 'operador' | 'analista_manutencao'

export type NodeKind = 'plant_unit' | 'department' | 'line' | 'asset'

export interface User {
  id: string
  email: string
  first_name: string
  last_name: string
  display_name: string
  role: Role | ''
  role_display?: string
  is_active: boolean
  is_service_account?: boolean
  date_joined?: string
  last_login?: string | null
}

export interface AuthResponse {
  access: string
  refresh: string
  user: User
  permissions: string[]
}

export interface PlantUnit {
  id: string
  name: string
  code: string
  address?: string
  is_archived: boolean
  departments_count?: number
  assets_count?: number
}

export interface Department {
  id: string
  name: string
  code: string
  plant_unit: string
  plant_unit_name?: string
  lines_count?: number
  is_archived: boolean
}

export interface ProductionLine {
  id: string
  name: string
  code: string
  department: string
  department_name?: string
  plant_unit?: string
  plant_unit_name?: string
  assets_count?: number
  is_archived: boolean
}

export interface Asset {
  id: string
  name: string
  code: string
  asset_type: string
  operational_status: string
  operational_status_display?: string
  plant_unit: string
  plant_unit_name?: string
  department: string
  department_name?: string
  line: string
  line_name?: string
  line_code?: string
  parent: string | null
  parent_name?: string
  depth: number
  path: string
  is_archived: boolean
  children_count?: number
  hierarchy?: Hierarchy
}

export interface Hierarchy {
  asset: { id: string; name: string; code: string }
  plant_unit: { id: string; name: string; code: string }
  department: { id: string; name: string }
  line: { id: string; name: string; code: string }
  path: string
  label: string
  depth: number
}

export interface AutocompleteItem {
  id: string
  name: string
  code: string
  label: string
  path?: string
  depth?: number
  hierarchy?: Hierarchy
  plant_unit?: string
  plant_unit_name?: string
  department_name?: string
}

export type DueState = 'atrasada' | 'vencendo' | 'no_prazo'

export interface Order {
  id: string
  number: number
  asset: string
  asset_detail: Asset
  description: string
  priority: 'baixa' | 'media' | 'alta' | 'critica'
  priority_display: string
  due_date: string | null
  status: 'solicitada' | 'aberta' | 'em_execucao' | 'encerrada' | 'cancelada'
  status_display: string
  assignee: string | null
  assignee_name: string | null
  assignee_display: string
  assignee_active: boolean | null
  due_state: DueState
  opened_at: string | null
  started_at: string | null
  closed_at: string | null
  closed_late: boolean
  created_at: string
  origin?: string | null
  executed_service?: string
  hours_worked?: string | null
  materials?: string
  cancel_reason?: string
  events?: OrderEvent[]
}

export interface OrderEvent {
  id: string
  event_type: string
  from_status: string
  to_status: string
  actor_name: string
  note: string
  metadata: Record<string, unknown>
  created_at: string
}

export interface OrderSummary {
  total: number
  open_total: number
  overdue: number
  due_soon: number
  on_time: number
  closed: number
  closed_late: number
  due_soon_days: number
  requests: number
}

export interface Paginated<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface OrderListResponse extends Paginated<Order> {
  summary: OrderSummary
  sections?: Record<DueState, Order[]>
}

export interface TelemetrySource {
  id: string
  asset: string
  asset_name: string
  asset_code: string
  asset_path: string
  line_name: string
  plant_unit_name: string
  topic: string
  expected_variables: string[]
  inactivity_limit_minutes: number
  is_active: boolean
  description: string
  last_message_at: string | null
  connected: boolean
  created_at: string
}

export interface TelemetryMessage {
  id: string
  source: string | null
  source_name: string | null
  topic: string
  received_at: string
  payload: Record<string, unknown> | null
  raw_payload: string
  status: string
  status_display: string
  error: string
}

export interface TelemetryGrouped {
  connected: TelemetrySource[]
  disconnected: TelemetrySource[]
  assets_without_source: Asset[]
  counts: { connected: number; disconnected: number; without_source: number }
}

export interface SeriesPoint {
  timestamp: string
  value: number | null
}

export interface SeriesResponse {
  variable: string
  numeric: boolean
  points: SeriesPoint[]
  gaps: number
  message?: string
}

export interface MqttBrokerStatus {
  enabled: boolean
  url: string
  username: string
  has_password: boolean
  client_id: string
  keepalive: number
  qos: number
  extra_topics: string[]
  verify_tls: boolean
  is_connected: boolean
  last_connected_at: string | null
  last_disconnected_at: string | null
  last_error: string
  last_message_at: string | null
  active_sources: number
  subscribed_topics: string[]
  updated_at: string
  worker_running?: boolean
  source_count?: number
}

export interface ApiKey {
  id: string
  name: string
  prefix: string
  suffix: string
  masked_key: string
  scopes: string[]
  service_user: string
  service_user_email: string
  expires_at: string | null
  revoked: boolean
  expired: boolean
  last_used_at: string | null
  created_at: string
  key?: string
}

export interface ApiScope {
  value: string
  label: string
}

export interface PowerBiReport {
  id: string
  name: string
  workspace_id: string
  report_id: string
  authorized_roles: Role[]
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface EmbedToken {
  embed_url: string
  embed_token: string
  expiration: string
}

export interface McpSettings {
  enabled: boolean
  write_enabled: boolean
  service_user: string | null
  service_user_email: string | null
  service_user_name: string | null
  available_service_users: Array<{
    id: string
    email: string
    display_name: string
    role: string
    is_service_account: boolean
  }>
  updated_at: string
}

export interface McpAudit {
  id: string
  tool: string
  params: Record<string, unknown>
  service_user_email: string | null
  result: 'success' | 'denied' | 'error'
  detail: string
  duration_ms: number
  created_at: string
}

export interface InventoryTreeNode {
  id: string
  kind: 'plant_unit' | 'department' | 'line' | 'asset'
  name: string
  code: string
  children?: InventoryTreeNode[]
  departments?: InventoryTreeNode[]
  lines?: InventoryTreeNode[]
  assets?: InventoryTreeNode[]
  operational_status?: string
  asset_type?: string
  depth?: number
  path?: string
}

export interface VariableInfo {
  name: string
  numeric: boolean
  count: number
  group?: string
  label?: string
}

export interface MlReading {
  t: string
  v: Record<string, number>
}

export interface MlVariable {
  name: string
  group: string
  label: string
  count: number
}

export interface MlDataset {
  readings: MlReading[]
  variables: MlVariable[]
  count: number
}

export interface MlMetrics {
  readings: number
  normal_readings: number
  marked_failures: number
  detected_failures: number
  recall: number | null
  false_alarms: number
  false_alarm_rate: number
  threshold: number
  threshold_basis: string
  persistence: number
  historical_orders: number
  dropped_variables: Array<{ variable: string; reason: string }>
  warning: string
  period: { start: string; end: string } | null
}

export interface MlScore {
  t: string
  score: number | null
  anomaly: boolean
  marked: boolean
}

export interface MlModel {
  id: string
  name: string
  asset: string
  asset_name: string
  source: string | null
  source_topic: string | null
  data_origin: 'historico' | 'importado'
  variables: string[]
  params: { method: string; threshold: number; variables: Array<{ name: string; mean: number; std: number }> }
  metrics: MlMetrics
  failure_marks: string[]
  persistence: number
  max_gap_minutes: number
  deployment: 'none' | 'background' | 'edge'
  deployment_display: string
  edge_broker_url: string
  edge_topic: string
  edge_last_seen_at: string | null
  edge_status: {
    broker_connected?: boolean
    broker_url?: string
    topic?: string
    messages_received?: number
    host?: string
  }
  edge_online: boolean
  last_score: number | null
  last_status: string
  last_reading_at: string | null
  consecutive: number
  readings_evaluated: number
  orders_opened: number
  created_at: string
  scores?: MlScore[]
}

export interface MlEvent {
  id: string
  reading_at: string
  score: number
  threshold: number
  contributions: Array<{ variable: string; z: number; value: number }>
  origin: 'background' | 'edge'
  order_id: string | null
  order_number: number | null
  order_status: string | null
  order_created: boolean
  created_at: string
}
