import { useEffect, useState } from 'react'
import { Database, Loader2, Table2 } from 'lucide-react'
import { getDataTablePage, getDataTables } from '../lib/api'
import type { TablePage, TableSummary } from '../lib/types'
import { Badge } from '../components/ui/Badge'
import { Card } from '../components/ui/Card'
import { PageHeader } from '../components/ui/PageHeader'
import { DataTable } from '../components/DataTable'
import type { DataTableSort } from '../components/DataTable'
import { FOCUS_RING } from '../lib/ui'

export function DataViewer() {
  const [tables, setTables] = useState<TableSummary[] | null>(null)
  const [tablesError, setTablesError] = useState<string | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [page, setPage] = useState(0)
  const [pageSize, setPageSize] = useState(10)
  const [sort, setSort] = useState<DataTableSort | null>(null)
  const [data, setData] = useState<TablePage | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getDataTables()
      .then((list) => {
        setTables(list)
        setSelected((prev) => prev ?? list[0]?.name ?? null)
      })
      .catch((e) => setTablesError(e instanceof Error ? e.message : String(e)))
  }, [])

  const active = tables?.find((table) => table.name === selected) ?? null

  useEffect(() => {
    if (!active) return
    let cancelled = false
    const sortColumn = sort ? active.columns[sort.column] : undefined
    setLoading(true)
    setError(null)
    getDataTablePage(active.name, {
      page: page + 1,
      pageSize,
      sort: sortColumn,
      order: sort?.direction,
    })
      .then((result) => {
        if (cancelled) return
        setData(result)
        setLoading(false)
      })
      .catch((e) => {
        if (cancelled) return
        setError(e instanceof Error ? e.message : String(e))
        setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [active, page, pageSize, sort])

  function selectTable(name: string) {
    if (name === selected) return
    setSelected(name)
    setPage(0)
    setSort(null)
    setData(null)
  }

  const currentData = data && active && data.table === active.name ? data : null

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex min-h-full max-w-7xl flex-col px-5 py-5 md:px-7 md:py-6">
          <PageHeader
            title="Data viewer"
            description="Browse the tables stored in the SQLite database."
            meta={['SQLite', tables ? `${tables.length} tables` : null]}
          />

          {tablesError && <p className="text-sm text-rose-600">Could not load tables: {tablesError}</p>}
          {!tables && !tablesError && <p className="text-sm text-muted">Loading tables…</p>}

          {tables && (
            <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 lg:grid-cols-[236px_minmax(0,1fr)]">
              <div className="min-w-0 lg:sticky lg:top-0 lg:self-start">
                <div className="mb-2.5 flex items-center gap-2.5">
                  <span aria-hidden="true" className="h-px w-5 bg-accent" />
                  <span className="font-mono text-[9.5px] font-medium uppercase tracking-[0.2em] text-ink-soft">
                    Tables
                  </span>
                  <span className="ml-auto font-mono text-[9.5px] tabular-nums text-muted">
                    {tables.length}
                  </span>
                </div>
                <Card className="p-1">
                  <div className="flex gap-1 overflow-x-auto lg:flex-col lg:gap-0.5 lg:overflow-visible">
                    {tables.map((table) => {
                      const selectedTable = table.name === selected
                      return (
                        <button
                          key={table.name}
                          type="button"
                          onClick={() => selectTable(table.name)}
                          aria-pressed={selectedTable}
                          className={`group flex shrink-0 items-center gap-2.5 rounded-[3px] border px-2.5 py-2 text-left text-[12px] transition-colors ${FOCUS_RING} ${
                            selectedTable
                              ? 'border-ink bg-ink text-surface'
                              : 'border-transparent text-ink-soft hover:border-line hover:bg-surface-muted hover:text-ink'
                          }`}
                        >
                          <span
                            className={`grid h-6 w-6 shrink-0 place-items-center rounded-[2px] border transition-colors ${
                              selectedTable
                                ? 'border-transparent bg-brand text-sidebar'
                                : 'border-line bg-surface text-muted group-hover:border-line-strong group-hover:text-ink'
                            }`}
                          >
                            <Table2 size={12} />
                          </span>
                          <span className="min-w-0 flex-1 truncate font-mono font-medium">
                            {table.name}
                          </span>
                          <span
                            className={`shrink-0 font-mono text-[10px] tabular-nums ${
                              selectedTable ? 'text-surface/60' : 'text-muted'
                            }`}
                          >
                            {table.row_count.toLocaleString()}
                          </span>
                        </button>
                      )
                    })}
                  </div>
                </Card>
              </div>

              {active && (
                <Card className="flex min-w-0 flex-col self-start overflow-hidden">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 border-b border-line px-4 py-3">
                    <div className="flex items-center gap-2">
                      <Database size={15} className="text-accent" />
                      <span className="font-display text-[19px] font-semibold tracking-[-0.015em] text-ink">
                        {active.name}
                      </span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <Badge>{active.columns.length} cols</Badge>
                      <Badge>{active.row_count.toLocaleString()} rows</Badge>
                    </div>
                    {loading && (
                      <Loader2
                        size={14}
                        className="ml-auto animate-spin text-muted"
                        aria-label="Loading"
                      />
                    )}
                  </div>

                  {error ? (
                    <p className="px-4 py-6 text-sm text-rose-600">Could not load rows: {error}</p>
                  ) : (
                    <DataTable
                      columns={active.columns}
                      rows={currentData?.rows ?? []}
                      loading={loading}
                      server={{
                        totalRows: currentData?.total_rows ?? active.row_count,
                        page: currentData ? currentData.page - 1 : page,
                        pageSize: currentData ? currentData.page_size : pageSize,
                        sort,
                        onPageChange: setPage,
                        onPageSizeChange: (nextSize) => {
                          setPageSize(nextSize)
                          setPage(0)
                        },
                        onSortChange: (nextSort) => {
                          setSort(nextSort)
                          setPage(0)
                        },
                      }}
                    />
                  )}
                </Card>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
