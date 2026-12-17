import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowUpRight, RefreshCw } from 'lucide-react'
import { getSummary } from '../lib/api'
import { formatValue } from '../lib/format'
import { FOCUS_RING } from '../lib/ui'
import type { DashboardFilters, DashboardSummary } from '../lib/types'
import { PageHeader } from '../components/ui/PageHeader'
import { SectionLabel } from '../components/ui/SectionLabel'
import { AskComposer } from '../components/ui/AskComposer'
import { ChartView } from '../components/ChartView'

const SOURCE_URL = 'https://www.kaggle.com/datasets/vivek468/superstore-dataset-final'

// Natural content height at scale 1 (page header, key metrics, 2x2 charts).
// On desktop the dashboard is zoomed down proportionally to fit the window
// instead of being squashed or scrolled.
const DESIGN_HEIGHT = 1040
const MIN_SCALE = 0.6

function useFitScale(containerRef: React.RefObject<HTMLDivElement | null>): number {
  const [scale, setScale] = useState(1)
  useEffect(() => {
    const el = containerRef.current
    if (!el) return
    const update = () => {
      if (!window.matchMedia('(min-width: 768px)').matches || el.clientHeight === 0) {
        setScale(1)
        return
      }
      // Below xl the KPI strip wraps to two rows, so the content is taller.
      const designHeight = window.matchMedia('(min-width: 1280px)').matches
        ? DESIGN_HEIGHT
        : DESIGN_HEIGHT + 90
      const next = Math.max(MIN_SCALE, Math.min(1, el.clientHeight / designHeight))
      setScale(Math.round(next * 100) / 100)
    }
    update()
    const observer = new ResizeObserver(update)
    observer.observe(el)
    return () => observer.disconnect()
  }, [containerRef])
  return scale
}

const HEADER_ACTION = `inline-flex h-8 items-center gap-1.5 rounded-[2px] border border-line-strong bg-transparent px-2.5 font-mono text-[9.5px] uppercase tracking-[0.12em] text-ink-soft transition-colors hover:border-ink/40 hover:text-ink ${FOCUS_RING}`

function FilterSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string
  value: string
  onChange: (value: string) => void
  options: { value: string; label: string }[]
}) {
  return (
    <label
      className={`inline-flex h-8 items-center gap-2 rounded-[2px] border border-line-strong bg-transparent px-2.5 font-mono text-[9.5px] uppercase tracking-[0.12em] text-muted transition-colors hover:border-ink/40 ${FOCUS_RING}`}
    >
      <span>{label}</span>
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="max-w-28 bg-transparent text-[9.5px] uppercase tracking-[0.12em] text-ink outline-none"
      >
        <option value="">All</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  )
}

function DashboardSkeleton() {
  return (
    <div role="status" className="animate-pulse">
      <span className="sr-only">Loading dataset overview…</span>
      <div aria-hidden="true">
        <div className="mb-6 border-b border-ink/80 pb-5">
          <div className="h-9 w-2/3 max-w-md rounded-[2px] bg-surface-muted" />
          <div className="mt-3 h-3.5 w-80 rounded-[2px] bg-surface-muted" />
          <div className="mt-5 flex flex-wrap gap-2">
            {Array.from({ length: 5 }).map((_, index) => (
              <div key={index} className="h-8 w-24 rounded-[2px] bg-surface-muted" />
            ))}
          </div>
        </div>
        <div className="mb-3 h-2.5 w-24 rounded bg-surface-muted" />
        <div className="grid grid-cols-2 gap-px border-y-2 border-line-strong bg-line sm:grid-cols-3 xl:grid-cols-6">
          {Array.from({ length: 6 }).map((_, index) => (
            <div key={index} className="bg-app px-4 py-4">
              <div className="h-2 w-14 rounded bg-surface-muted" />
              <div className="mt-3 h-7 w-24 rounded-[2px] bg-surface-muted" />
            </div>
          ))}
        </div>
        <div className="mb-3 mt-7 h-2.5 w-20 rounded bg-surface-muted" />
        <div className="grid grid-cols-1 gap-x-8 gap-y-8 md:grid-cols-2">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index} className="flex h-[300px] flex-col border-t-2 border-line-strong pt-2.5">
              <div className="mb-2 h-4 w-44 rounded bg-surface-muted" />
              <div className="flex-1 rounded-[2px] bg-surface-muted" />
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

export function Dashboard() {
  const navigate = useNavigate()
  const [summary, setSummary] = useState<DashboardSummary | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [prompt, setPrompt] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const [filters, setFilters] = useState<DashboardFilters>({})

  const load = useCallback(() => {
    setError(null)
    setRefreshing(true)
    getSummary(filters)
      .then(setSummary)
      .catch((e) => setError(e instanceof Error ? e.message : String(e)))
      .finally(() => setRefreshing(false))
  }, [filters])

  useEffect(() => {
    load()
  }, [load])

  function updateFilter(key: keyof DashboardFilters, value: string) {
    setFilters((current) => {
      const next = { ...current }
      if (value) next[key] = value
      else delete next[key]
      return next
    })
  }

  const activeFilterCount = Object.values(filters).filter(Boolean).length

  function ask(question: string) {
    if (!question.trim()) return
    navigate(`/chat?prompt=${encodeURIComponent(question.trim())}&new=1`)
  }

  const viewportRef = useRef<HTMLDivElement>(null)
  const fitScale = useFitScale(viewportRef)

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div ref={viewportRef} className="min-h-0 flex-1 overflow-y-auto">
        <div
          className="mx-auto flex min-h-full max-w-7xl flex-col px-5 py-5 md:px-8 md:py-7"
          style={fitScale < 1 ? { zoom: fitScale } : undefined}
        >
          <PageHeader
            title="Sales and profit overview"
            description="How the Superstore business is performing across revenue, profit, orders and customers."
            meta={
              summary?.filter_options
                ? [
                    <div key="filters" className="flex flex-wrap items-center gap-2">
                      <FilterSelect
                        label="Year"
                        value={filters.year ?? ''}
                        onChange={(value) => updateFilter('year', value)}
                        options={summary.filter_options.years.map((year) => ({ value: year, label: year }))}
                      />
                      <FilterSelect
                        label="Month"
                        value={filters.month ?? ''}
                        onChange={(value) => updateFilter('month', value)}
                        options={summary.filter_options.months}
                      />
                      <FilterSelect
                        label="Region"
                        value={filters.region ?? ''}
                        onChange={(value) => updateFilter('region', value)}
                        options={summary.filter_options.regions.map((region) => ({ value: region, label: region }))}
                      />
                      <FilterSelect
                        label="Segment"
                        value={filters.segment ?? ''}
                        onChange={(value) => updateFilter('segment', value)}
                        options={summary.filter_options.segments.map((segment) => ({ value: segment, label: segment }))}
                      />
                      <FilterSelect
                        label="Category"
                        value={filters.category ?? ''}
                        onChange={(value) => updateFilter('category', value)}
                        options={summary.filter_options.categories.map((category) => ({ value: category, label: category }))}
                      />
                      {activeFilterCount > 0 && (
                        <button type="button" onClick={() => setFilters({})} className={HEADER_ACTION}>
                          Clear
                        </button>
                      )}
                    </div>,
                  ]
                : undefined
            }
            actions={
              <>
                <button type="button" onClick={load} disabled={refreshing} className={HEADER_ACTION}>
                  <RefreshCw size={12} className={refreshing ? 'animate-spin' : undefined} />
                  Refresh
                </button>
                <a href={SOURCE_URL} target="_blank" rel="noreferrer" className={HEADER_ACTION}>
                  Kaggle source
                  <ArrowUpRight size={12} />
                </a>
              </>
            }
          />

          {error && !summary && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-[3px] border border-rose-200 bg-rose-50/70 px-4 py-3">
              <p className="text-[13px] text-rose-700">Could not load dashboard data: {error}</p>
              <button
                type="button"
                onClick={load}
                className="inline-flex items-center gap-1.5 rounded-[2px] border border-rose-200 bg-surface px-3 py-1.5 text-xs font-semibold text-rose-700 transition-colors hover:bg-rose-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-400/60"
              >
                <RefreshCw size={13} /> Retry
              </button>
            </div>
          )}
          {!summary && !error && <DashboardSkeleton />}

          {summary && (
            <>
              <section className="mb-6">
                <SectionLabel>Key metrics</SectionLabel>
                <div className="grid grid-cols-2 gap-px border-y-2 border-ink bg-line sm:grid-cols-3 xl:grid-cols-6">
                  {summary.kpis.map((kpi) => (
                    <div key={kpi.label} className="min-w-0 bg-app px-3.5 py-3.5 xl:px-4">
                      <div className="truncate font-mono text-[9px] uppercase tracking-[0.16em] text-muted">
                        {kpi.label}
                      </div>
                      <div className="mt-2 font-display text-[27px] font-semibold leading-none tracking-[-0.03em] text-ink [font-variant-numeric:tabular-nums] xl:text-[30px]">
                        {formatValue(kpi.value, kpi.format)}
                      </div>
                      {kpi.hint && (
                        <div className="mt-2 hidden truncate font-serif text-[11px] italic leading-none text-muted xl:block">
                          {kpi.hint}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </section>

              <section className="pb-3">
                <SectionLabel>Key trends</SectionLabel>
                <div className="grid grid-cols-1 gap-x-8 gap-y-7 md:grid-cols-2">
                  {summary.charts.slice(0, 4).map((chart) => (
                    <figure
                      key={chart.title}
                      className="flex h-[290px] min-w-0 flex-col md:h-[300px]"
                    >
                      <figcaption className="flex items-baseline gap-3 border-t-2 border-ink pb-1.5 pt-2">
                        <span
                          aria-hidden="true"
                          className="h-2 w-2 shrink-0 translate-y-[-1px] bg-brand"
                        />
                        <h2 className="truncate font-display text-[15px] font-semibold leading-tight tracking-[-0.01em] text-ink">
                          {chart.title}
                        </h2>
                      </figcaption>
                      <div className="min-h-0 flex-1 border-b border-line pb-1">
                        <ChartView
                          spec={chart.spec}
                          chartId={chart.chart_id}
                          conversationId="dashboard"
                          hideTitle
                          compact
                          fill
                        />
                      </div>
                    </figure>
                  ))}
                </div>
              </section>
            </>
          )}
        </div>
      </div>

      <div className="shrink-0 px-5 pb-4 pt-2 md:px-8">
        <div className="mx-auto max-w-3xl">
          <AskComposer
            value={prompt}
            onChange={setPrompt}
            onSubmit={ask}
            placeholder="Ask anything about your data…"
            ariaLabel="Ask a question about the data"
          />
        </div>
      </div>
    </div>
  )
}
