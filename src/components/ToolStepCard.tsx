import { useEffect, useState } from 'react'
import { CheckCircle2, ChevronDown, Loader2, XCircle } from 'lucide-react'
import type { ToolStep } from '../lib/types'
import { formatSql } from '../lib/sql'

// Argument keys that are internal plumbing, never useful to a person.
const INTERNAL_ARG_KEYS = new Set(['id', 'result_id', 'chart_id', 'conversation_id'])

// Discovery tools show their result inside the expanded card: the row stays
// minimal (tool name only) and there are no arguments worth rendering.
const RESULT_IN_BODY = new Set(['get_tables', 'get_schema'])

const ARG_LABELS: Record<string, string> = {
  sql: 'SQL',
  table_name: 'Table',
  columns: 'Columns',
  spec: 'Chart',
  title: 'Title',
  value_column: 'Value column',
  label: 'Label',
  aggregation: 'Aggregation',
  format: 'Format',
  max_rows: 'Max rows',
}

function compact(value: unknown, limit = 120): string {
  let text: string
  try {
    text = JSON.stringify(value) ?? String(value)
  } catch {
    text = String(value)
  }
  return text.length > limit ? `${text.slice(0, limit)}…` : text
}

function describeSpec(spec: unknown): string | null {
  if (!spec || typeof spec !== 'object') return null
  const { data, layout } = spec as { data?: unknown; layout?: unknown }
  const types = Array.isArray(data)
    ? [
        ...new Set(
          data
            .map((trace) =>
              trace && typeof trace === 'object'
                ? String((trace as { type?: unknown }).type ?? '')
                : '',
            )
            .filter(Boolean),
        ),
      ]
    : []
  const rawTitle =
    layout && typeof layout === 'object' ? (layout as { title?: unknown }).title : undefined
  const title =
    typeof rawTitle === 'string'
      ? rawTitle
      : rawTitle && typeof rawTitle === 'object' && typeof (rawTitle as { text?: unknown }).text === 'string'
        ? String((rawTitle as { text: unknown }).text)
        : ''
  const descriptor = [types.length ? types.join(' + ') : 'chart', title].filter(Boolean).join(' · ')
  return descriptor || null
}

function formatArg(name: string, value: unknown): string {
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  if (name === 'spec') {
    const descriptor = describeSpec(value)
    if (descriptor) return descriptor
  }
  if (Array.isArray(value)) {
    if (value.every((item) => typeof item === 'string' || typeof item === 'number')) {
      return value.join(', ')
    }
    return compact(value)
  }
  if (value && typeof value === 'object') return compact(value)
  return String(value)
}

function isEmptyArg(value: unknown): boolean {
  if (value === null || value === undefined || value === '') return true
  if (Array.isArray(value)) return value.length === 0
  if (typeof value === 'object') return Object.keys(value as object).length === 0
  return false
}

export function ToolStepCard({
  step,
  defaultOpen = false,
}: {
  step: ToolStep
  defaultOpen?: boolean
}) {
  const running = step.status === 'running'
  const ok = step.status === 'ok'
  const [open, setOpen] = useState(running || defaultOpen)
  useEffect(() => {
    if (defaultOpen) setOpen(true)
  }, [defaultOpen])
  const summary = step.summary || ''
  const resultInBody = RESULT_IN_BODY.has(step.tool)
  const short = summary.length > 140 ? `${summary.slice(0, 140)}…` : summary
  const errorText = !running && !ok && !resultInBody ? summary : ''
  const entries = resultInBody
    ? []
    : Object.entries(step.args ?? {}).filter(
        ([key, value]) => !INTERNAL_ARG_KEYS.has(key) && !isEmptyArg(value),
      )
  const bodySummary = resultInBody ? summary : ''
  const hasBody = entries.length > 0 || Boolean(errorText) || Boolean(bodySummary)

  return (
    <details
      className="group rounded-[2px] border border-line bg-surface"
      open={open}
      onToggle={(event) => setOpen((event.currentTarget as HTMLDetailsElement).open)}
    >
      <summary className="flex cursor-pointer items-center gap-2 px-2.5 py-2 text-[11px] transition-colors hover:bg-surface-muted/50">
        {running ? (
          <Loader2 size={12} className="animate-spin text-accent" />
        ) : ok ? (
          <CheckCircle2 size={12} className="text-emerald-600" />
        ) : (
          <XCircle size={12} className="text-rose-600" />
        )}
        <span className="shrink-0 font-mono font-medium text-ink">{step.tool}</span>
        {!resultInBody && (
          <span className="truncate text-muted" title={summary}>
            {short}
          </span>
        )}
        {step.duration_ms > 0 && (
          <span className="ml-auto shrink-0 font-mono text-[10px] tabular-nums text-muted">
            {step.duration_ms} ms
          </span>
        )}
        <ChevronDown
          size={12}
          className="shrink-0 text-muted transition-transform group-open:rotate-180"
        />
      </summary>
      {hasBody && (
        <div className="space-y-2 border-t border-line px-2.5 py-2 text-xs">
          {entries.map(([key, value]) =>
            key === 'sql' && typeof value === 'string' ? (
              <div key={key}>
                <div className="mb-1 font-mono text-[10px] uppercase tracking-[0.12em] text-muted">
                  SQL
                </div>
                <pre className="max-h-48 overflow-auto whitespace-pre-wrap rounded-[2px] bg-surface-muted p-2 font-mono text-[10.5px] leading-relaxed text-ink-soft">
                  {formatSql(value)}
                </pre>
              </div>
            ) : (
              <div key={key} className="flex items-baseline gap-2">
                <span className="shrink-0 font-mono text-[10px] uppercase tracking-[0.1em] text-muted">
                  {ARG_LABELS[key] ?? key.replace(/_/g, ' ')}
                </span>
                <span className="min-w-0 break-words text-[11.5px] leading-relaxed text-ink-soft">
                  {formatArg(key, value)}
                </span>
              </div>
            ),
          )}
          {bodySummary && (
            <div
              className={
                !ok && !running
                  ? 'max-h-48 overflow-auto whitespace-pre-wrap break-words rounded-[2px] bg-rose-50 p-2 font-mono text-[10.5px] leading-relaxed text-rose-700'
                  : 'whitespace-pre-wrap break-words text-[11.5px] leading-relaxed text-ink-soft'
              }
            >
              {bodySummary}
            </div>
          )}
          {errorText && (
            <div className="max-h-48 overflow-auto whitespace-pre-wrap break-words rounded-[2px] bg-rose-50 p-2 font-mono text-[10.5px] leading-relaxed text-rose-700">
              {errorText.length > 2000 ? `${errorText.slice(0, 2000)}… (truncated)` : errorText}
            </div>
          )}
        </div>
      )}
    </details>
  )
}
