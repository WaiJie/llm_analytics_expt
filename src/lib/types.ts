export interface Kpi {
  label: string
  value: number
  format: string
  hint?: string
}

export interface ChartSpec {
  data: unknown[]
  layout: Record<string, unknown>
}

export interface DashboardChart {
  title: string
  chart_id: string
  spec?: ChartSpec
}

export interface DashboardFilters {
  year?: string
  month?: string
  region?: string
  segment?: string
  category?: string
}

export interface FilterOption {
  value: string
  label: string
}

export interface FilterOptions {
  years: string[]
  months: FilterOption[]
  regions: string[]
  segments: string[]
  categories: string[]
}

export interface DashboardSummary {
  dataset: string
  kpis: Kpi[]
  charts: DashboardChart[]
  tables: string[]
  filters?: DashboardFilters
  filter_options?: FilterOptions
}

export interface TableSummary {
  name: string
  columns: string[]
  row_count: number
}

export interface TablePage {
  table: string
  columns: string[]
  rows: unknown[][]
  total_rows: number
  page: number
  page_size: number
  page_count: number
  sort: string | null
  order: 'asc' | 'desc' | null
}

export interface ToolStep {
  id: string
  tool: string
  args: Record<string, unknown>
  status: 'running' | 'ok' | 'error'
  summary: string
  duration_ms: number
}

export type Artifact =
  | { type: 'chart'; title: string; chart_id?: string; spec?: ChartSpec }
  | { type: 'table'; title: string; columns: string[]; rows: unknown[][]; total_rows: number }
  | { type: 'kpi'; label: string; value: number; format: string }

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  reasoning?: string
  artifacts?: Artifact[]
  steps?: ToolStep[]
}

export interface ConversationSummary {
  id: string
  title: string
  created_at: number
  message_count: number
  kind?: 'chat' | 'demo'
}

export interface ConversationDetail {
  id: string
  title: string
  messages: ChatMessage[]
}

export type StreamEvent =
  | { type: 'conversation'; conversation_id: string }
  | { type: 'token'; text: string }
  | { type: 'reasoning'; text: string }
  | { type: 'step_start'; id: string; tool: string; args: Record<string, unknown> }
  | { type: 'step'; id: string; tool: string; args: Record<string, unknown>; status: 'ok' | 'error'; summary: string; duration_ms: number }
  | { type: 'message'; role: 'assistant'; content: string; reasoning: string; artifacts: Artifact[]; steps: ToolStep[] }
  | { type: 'done'; conversation_id: string }
  | { type: 'error'; message: string }
