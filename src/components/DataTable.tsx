import { useMemo, useState } from 'react'
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, ChevronsUpDown } from 'lucide-react'
import { FOCUS_RING } from '../lib/ui'

export interface DataTableSort {
  column: number
  direction: 'asc' | 'desc'
}

export interface DataTableServer {
  totalRows: number
  page: number
  pageSize: number
  sort: DataTableSort | null
  onPageChange: (page: number) => void
  onPageSizeChange: (pageSize: number) => void
  onSortChange: (sort: DataTableSort | null) => void
}

interface DataTableProps {
  columns: string[]
  rows: unknown[][]
  server?: DataTableServer
  loading?: boolean
}

const PAGE_SIZES = [10, 25, 50, 100]

function compareCells(a: unknown, b: unknown): number {
  if (a == null && b == null) return 0
  if (a == null) return 1
  if (b == null) return -1
  if (typeof a === 'number' && typeof b === 'number') return a - b
  return String(a).localeCompare(String(b), undefined, { numeric: true, sensitivity: 'base' })
}

function formatCell(cell: unknown): string {
  if (cell == null) return '—'
  return typeof cell === 'number' ? cell.toLocaleString() : String(cell)
}

export function DataTable({ columns, rows, server, loading = false }: DataTableProps) {
  const [localSort, setLocalSort] = useState<DataTableSort | null>(null)
  const [localPage, setLocalPage] = useState(0)
  const [localPageSize, setLocalPageSize] = useState(PAGE_SIZES[0])

  const sort = server ? server.sort : localSort
  const page = server ? server.page : localPage
  const pageSize = server ? server.pageSize : localPageSize

  const ordered = useMemo(() => {
    const indexed = rows.map((row, index) => ({ row, index }))
    if (server || !localSort) return indexed
    const factor = localSort.direction === 'asc' ? 1 : -1
    return indexed.sort(
      (a, b) =>
        factor * compareCells(a.row[localSort.column], b.row[localSort.column]) || a.index - b.index,
    )
  }, [rows, localSort, server])

  const numericColumns = useMemo(
    () =>
      columns.map(
        (_, index) =>
          rows.length > 0 && rows.every((row) => row[index] == null || typeof row[index] === 'number'),
      ),
    [columns, rows],
  )

  const totalRows = server ? server.totalRows : ordered.length
  const pageCount = Math.max(1, Math.ceil(totalRows / pageSize))
  const current = Math.min(Math.max(page, 0), pageCount - 1)
  const start = current * pageSize
  const visible = server
    ? rows.map((row, index) => ({ row, index }))
    : ordered.slice(start, start + pageSize)

  function toggleSort(column: number) {
    let next: DataTableSort | null
    if (sort?.column !== column) next = { column, direction: 'asc' }
    else if (sort.direction === 'asc') next = { column, direction: 'desc' }
    else next = null
    if (server) {
      server.onSortChange(next)
    } else {
      setLocalPage(0)
      setLocalSort(next)
    }
  }

  function changePage(nextPage: number) {
    if (server) server.onPageChange(nextPage)
    else setLocalPage(nextPage)
  }

  function changePageSize(nextSize: number) {
    if (server) {
      server.onPageSizeChange(nextSize)
    } else {
      setLocalPageSize(nextSize)
      setLocalPage(0)
    }
  }

  function sortIcon(column: number) {
    if (sort?.column !== column)
      return <ChevronsUpDown size={11} className="text-muted transition-colors group-hover/sort:text-ink" />
    return sort.direction === 'asc' ? (
      <ArrowUp size={11} className="text-accent" />
    ) : (
      <ArrowDown size={11} className="text-accent" />
    )
  }

  return (
    <div>
      <div
        className={`overflow-x-auto ${loading && visible.length > 0 ? 'opacity-60 transition-opacity' : ''}`}
      >
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-ink/60">
              {columns.map((column, index) => (
                <th
                  key={column}
                  aria-sort={
                    sort?.column === index
                      ? sort.direction === 'asc'
                        ? 'ascending'
                        : 'descending'
                      : 'none'
                  }
                  className={`whitespace-nowrap px-4 py-2.5 font-mono text-[9.5px] font-medium uppercase tracking-[0.12em] text-muted ${
                    numericColumns[index] ? 'text-right' : ''
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => toggleSort(index)}
                    className={`group/sort -mx-1 inline-flex items-center gap-1 rounded px-1 py-0.5 transition-colors hover:bg-surface-muted hover:text-ink ${FOCUS_RING} ${
                      numericColumns[index] ? 'flex-row-reverse' : ''
                    }`}
                  >
                    {column}
                    {sortIcon(index)}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visible.map(({ row, index }) => (
              <tr
                key={index}
                className="border-b border-line/70 text-ink-soft transition-colors last:border-b-0 hover:bg-surface-muted/50"
              >
                {row.map((cell, cellIndex) => (
                  <td
                    key={cellIndex}
                    className={`whitespace-nowrap px-4 py-2 ${
                      numericColumns[cellIndex]
                        ? 'text-right font-mono text-[11px] tabular-nums'
                        : ''
                    }`}
                  >
                    {formatCell(cell)}
                  </td>
                ))}
              </tr>
            ))}
            {visible.length === 0 && (
              <tr>
                <td
                  colSpan={Math.max(columns.length, 1)}
                  className="px-4 py-8 text-center text-[12px] text-muted"
                >
                  {loading ? 'Loading rows…' : 'No rows to display.'}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-line bg-surface px-4 py-2.5 font-mono text-[9.5px] uppercase tracking-[0.1em] text-muted">
        <label className="flex items-center gap-1.5">
          Rows
          <select
            value={pageSize}
            onChange={(event) => changePageSize(Number(event.target.value))}
            className={`rounded-[2px] border border-line bg-surface px-1.5 py-1 text-[11px] text-ink outline-none transition-colors hover:border-line-strong ${FOCUS_RING}`}
          >
            {PAGE_SIZES.map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </select>
        </label>

        <span className="ml-auto tabular-nums">
          {totalRows ? `${start + 1}–${Math.min(start + pageSize, totalRows)} of ${totalRows}` : '0 rows'}
        </span>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            aria-label="Previous page"
            disabled={current === 0}
            onClick={() => changePage(current - 1)}
            className={`grid h-6 w-6 place-items-center rounded-[2px] border border-line bg-surface text-ink transition-colors enabled:hover:border-line-strong enabled:hover:bg-surface-muted disabled:cursor-not-allowed disabled:opacity-40 ${FOCUS_RING}`}
          >
            <ChevronLeft size={13} />
          </button>
          <span className="tabular-nums">
            {current + 1} / {pageCount}
          </span>
          <button
            type="button"
            aria-label="Next page"
            disabled={current >= pageCount - 1}
            onClick={() => changePage(current + 1)}
            className={`grid h-6 w-6 place-items-center rounded-[2px] border border-line bg-surface text-ink transition-colors enabled:hover:border-line-strong enabled:hover:bg-surface-muted disabled:cursor-not-allowed disabled:opacity-40 ${FOCUS_RING}`}
          >
            <ChevronRight size={13} />
          </button>
        </div>
      </div>
    </div>
  )
}
