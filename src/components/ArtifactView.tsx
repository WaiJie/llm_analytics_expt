import { BarChart3, Table2 } from 'lucide-react'
import { useChat } from '../context/ChatContext'
import { Card } from './ui/Card'
import { ChartView } from './ChartView'
import { DataTable } from './DataTable'
import { formatValue } from '../lib/format'
import type { Artifact } from '../lib/types'

export function ArtifactView({ artifact }: { artifact: Artifact }) {
  const { currentId } = useChat()
  if (artifact.type === 'chart') {
    return (
      <Card className="my-3 overflow-hidden">
        <div className="flex items-center gap-2 border-b border-line px-3.5 py-2.5">
          <BarChart3 size={14} className="text-accent" />
          <span className="font-display text-[14px] font-semibold tracking-[-0.01em] text-ink">
            {artifact.title}
          </span>
        </div>
        <div className="p-2">
          <ChartView
            spec={artifact.spec}
            chartId={artifact.chart_id}
            conversationId={currentId ?? undefined}
          />
        </div>
      </Card>
    )
  }

  if (artifact.type === 'table') {
    return (
      <Card className="my-3 overflow-hidden">
        <div className="flex items-center gap-2 border-b border-line px-4 py-2.5">
          <Table2 size={14} className="text-accent" />
          <span className="font-display text-[14px] font-semibold tracking-[-0.01em] text-ink">
            {artifact.title}
          </span>
          <span className="ml-auto font-mono text-[9.5px] uppercase tracking-[0.12em] text-muted">
            {artifact.total_rows} rows total
          </span>
        </div>
        <DataTable columns={artifact.columns} rows={artifact.rows} />
      </Card>
    )
  }

  return (
    <Card className="my-3 inline-flex min-w-44 flex-col gap-2 bg-accent-soft/45 px-4 py-4">
      <span className="font-mono text-[9.5px] uppercase tracking-[0.18em] text-muted">
        {artifact.label}
      </span>
      <span className="font-display text-[36px] font-semibold leading-none tracking-[-0.02em] text-ink [font-variant-numeric:tabular-nums]">
        {formatValue(artifact.value, artifact.format)}
      </span>
    </Card>
  )
}
