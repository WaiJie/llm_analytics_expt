// Thin typed wrappers around the backend REST and SSE endpoints.
import type {
  ChatMessage,
  ConversationDetail,
  ConversationSummary,
  DashboardFilters,
  DashboardSummary,
  StreamEvent,
  ChartSpec,
  TablePage,
  TableSummary,
} from './types'

async function json<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init)
  if (!response.ok) {
    throw new Error(`${response.status} ${response.statusText}`)
  }
  return (await response.json()) as T
}

export function getSummary(filters: DashboardFilters = {}): Promise<DashboardSummary> {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (value) query.set(key, value)
  }
  const suffix = query.toString()
  return json<DashboardSummary>(`/api/dataset/summary${suffix ? `?${suffix}` : ''}`)
}

export function getDataTables(): Promise<TableSummary[]> {
  return json<{ tables: TableSummary[] }>('/api/data/tables').then((payload) => payload.tables)
}

export function getDataTablePage(
  table: string,
  params: { page: number; pageSize: number; sort?: string; order?: 'asc' | 'desc' },
): Promise<TablePage> {
  const query = new URLSearchParams({
    page: String(params.page),
    page_size: String(params.pageSize),
  })
  if (params.sort) {
    query.set('sort', params.sort)
    query.set('order', params.order ?? 'asc')
  }
  return json<TablePage>(`/api/data/tables/${encodeURIComponent(table)}?${query.toString()}`)
}

export function listConversations(): Promise<ConversationSummary[]> {
  return json<ConversationSummary[]>('/api/conversations')
}

export function syncDemoConversations(): Promise<{ synced: number }> {
  return json('/api/demo/sync', { method: 'POST' })
}

export function createConversation(): Promise<{ id: string; title: string }> {
  return json('/api/conversations', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title: 'New conversation' }),
  })
}

export function getConversation(id: string): Promise<ConversationDetail> {
  return json<ConversationDetail>(`/api/conversations/${id}`)
}

export function deleteConversation(id: string): Promise<void> {
  return json(`/api/conversations/${id}`, { method: 'DELETE' })
}

export function deleteAllConversations(): Promise<{ deleted: number }> {
  return json('/api/conversations', { method: 'DELETE' })
}

export function getChart(conversationId: string, chartId: string): Promise<ChartSpec> {
  return json<{ spec: ChartSpec }>(
    `/api/conversations/${encodeURIComponent(conversationId)}/charts/${encodeURIComponent(chartId)}`,
  ).then((payload) => payload.spec)
}

export async function streamChat(
  message: string,
  conversationId: string | undefined,
  onEvent: (event: StreamEvent) => void,
): Promise<void> {
  const response = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      message,
      conversation_id: conversationId || undefined,
    }),
  })
  if (!response.ok || !response.body) {
    throw new Error(`Chat request failed: ${response.status} ${response.statusText}`)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const frames = buffer.split('\n\n')
    buffer = frames.pop() ?? ''
    for (const frame of frames) {
      const line = frame.split('\n').find((l) => l.startsWith('data: '))
      if (!line) continue
      try {
        onEvent(JSON.parse(line.slice(6)) as StreamEvent)
      } catch {
        // Ignore malformed frames rather than breaking the stream.
      }
    }
  }
}

export function toChatMessage(m: ChatMessage): ChatMessage {
  return m
}
