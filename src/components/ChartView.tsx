import { lazy, Suspense, useEffect, useState } from 'react'
import { getChart } from '../lib/api'
import type { ChartSpec } from '../lib/types'

// Plotly is large; load it only when a chart is actually displayed.
const Plot = lazy(() => import('react-plotly.js'))

// Matches backend.tools.presentation.BRAND_COLORWAY so live and stored charts agree.
const BRAND_COLORWAY = ['#2a251d', '#c7912a', '#a2523b', '#5b6b73', '#7e7a45', '#b49b74']
// Warm hairline tints for Plotly's default cool grid and axis rails.
const WARM_AXIS = {
  gridcolor: 'rgba(29,26,21,0.08)',
  linecolor: 'rgba(29,26,21,0.28)',
  zerolinecolor: 'rgba(29,26,21,0.12)',
}

interface ChartViewProps {
  spec?: ChartSpec
  chartId?: string
  conversationId?: string
  hideTitle?: boolean
  height?: number
  compact?: boolean
  fill?: boolean
}

export function ChartView({
  spec,
  chartId,
  conversationId,
  hideTitle,
  height = 340,
  compact,
  fill,
}: ChartViewProps) {
  const [loaded, setLoaded] = useState<ChartSpec | null>(spec ?? null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (spec) {
      setLoaded(spec)
      setError(null)
      return
    }
    if (!chartId || !conversationId) return
    let active = true
    setLoaded(null)
    setError(null)
    getChart(conversationId, chartId)
      .then((value) => {
        if (active) setLoaded(value)
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : String(e))
      })
    return () => {
      active = false
    }
  }, [spec, chartId, conversationId])

  if (error) {
    return (
      <div className="grid h-full min-h-16 place-items-center text-xs text-rose-600">
        Chart unavailable
      </div>
    )
  }
  if (!loaded) {
    return (
      <div
        className="animate-pulse rounded-[2px] bg-surface-muted"
        style={{ height: fill ? '100%' : height }}
      />
    )
  }

  const layoutRecord = loaded.layout as Record<string, unknown>
  const allTraces = Array.isArray(loaded.data)
    ? (loaded.data as Array<Record<string, unknown>>).filter(
        (trace) => trace && typeof trace === 'object',
      )
    : []
  const visibleTraces = allTraces.filter((trace) => trace.showlegend !== false)
  const pieTrace =
    visibleTraces.length === 1 && visibleTraces[0].type === 'pie'
      ? visibleTraces[0]
      : null
  const pieLabels = pieTrace && Array.isArray(pieTrace.labels) ? pieTrace.labels : null
  const hasPieSlices = pieTrace != null && (pieLabels == null || pieLabels.length > 1)
  // Single-color/single-series charts have nothing to disambiguate, so no legend.
  const needsLegend = visibleTraces.length > 1 || hasPieSlices
  const storedLegend =
    layoutRecord.legend && typeof layoutRecord.legend === 'object'
      ? (layoutRecord.legend as Record<string, unknown>)
      : {}
  const legendFont =
    storedLegend.font && typeof storedLegend.font === 'object'
      ? (storedLegend.font as Record<string, unknown>)
      : {}
  const storedMargin =
    layoutRecord.margin && typeof layoutRecord.margin === 'object'
      ? (layoutRecord.margin as Record<string, unknown>)
      : {}
  const storedRight = typeof storedMargin.r === 'number' ? storedMargin.r : 0
  const storedTop = typeof storedMargin.t === 'number' ? storedMargin.t : 0
  const legendLabelLengths = visibleTraces.flatMap((trace) => {
    if (trace.type === 'pie' && Array.isArray(trace.labels)) {
      return trace.labels.map((label) => String(label).length)
    }
    return [String(trace.name ?? '').length]
  })
  const longestLegendLabel = legendLabelLengths.length
    ? Math.max(...legendLabelLengths)
    : 0
  const totalLegendChars = visibleTraces.reduce(
    (sum, trace) =>
      sum +
      (trace.type === 'pie' && Array.isArray(trace.labels)
        ? trace.labels.reduce((inner, label) => inner + String(label).length + 4, 0)
        : String(trace.name ?? '').length + 4),
    0,
  )
  const sideByDefault =
    hasPieSlices || visibleTraces.length > 4 || totalLegendChars > 72
  // Compact dashboard cards have hidden titles, so an above-plot legend always
  // fits. Full charts use the right side for pies/crowded legends, otherwise
  // above the plot — never below rotated x-axis labels.
  const useSideLegend = needsLegend && !compact && sideByDefault
  const useAboveLegend = needsLegend && !useSideLegend
  const legendLayout: Record<string, unknown> = !needsLegend
    ? { showlegend: false, legend: undefined }
    : useSideLegend
      ? {
          showlegend: true,
          legend: {
            ...storedLegend,
            orientation: 'v',
            x: 1.02,
            xanchor: 'left',
            y: 0.5,
            yanchor: 'middle',
            bgcolor: 'rgba(0,0,0,0)',
            borderwidth: 0,
            font: { ...legendFont, size: 11 },
          },
        }
      : {
          showlegend: true,
          legend: {
            ...storedLegend,
            orientation: 'h',
            x: 0.5,
            xanchor: 'center',
            y: 1.02,
            yanchor: 'bottom',
            bgcolor: 'rgba(0,0,0,0)',
            borderwidth: 0,
            font: { ...legendFont, size: compact ? 9 : 11 },
          },
        }
  const marginLayout: Record<string, unknown> = useSideLegend
    ? {
        margin: {
          ...storedMargin,
          r: Math.max(storedRight, Math.max(110, Math.min(210, 54 + longestLegendLabel * 6))),
        },
      }
    : useAboveLegend
      ? {
          margin: {
            ...storedMargin,
            t: Math.max(storedTop, compact ? 36 : 86),
          },
        }
      : {}
  const rawTitle = layoutRecord.title
  const titleLayout = hideTitle
    ? { title: undefined }
    : useAboveLegend
      ? {
          title:
            typeof rawTitle === 'string'
              ? {
                  text: rawTitle,
                  x: 0.5,
                  xanchor: 'center',
                  y: 0.98,
                  yref: 'container',
                  yanchor: 'top',
                }
              : rawTitle && typeof rawTitle === 'object'
                ? {
                    ...(rawTitle as Record<string, unknown>),
                    y: 0.98,
                    yref: 'container',
                    yanchor: 'top',
                  }
                : rawTitle,
        }
      : {}
  const hasSecondaryAxis = layoutRecord.yaxis2 != null
  const storedX = (loaded.layout.xaxis as Record<string, unknown>) ?? {}
  const storedY = (loaded.layout.yaxis as Record<string, unknown>) ?? {}
  const storedY2 = (loaded.layout.yaxis2 as Record<string, unknown>) ?? {}
  const axisLayout = {
    xaxis: { ...WARM_AXIS, ...storedX },
    yaxis: { ...WARM_AXIS, ...storedY },
    ...(hasSecondaryAxis ? { yaxis2: { ...WARM_AXIS, ...storedY2 } } : {}),
  }
  const compactLayout = compact
    ? {
        margin: { l: 42, r: hasSecondaryAxis ? 46 : 10, t: needsLegend ? 36 : 6, b: 38 },
        xaxis: { ...axisLayout.xaxis, automargin: true, tickfont: { size: 9 } },
        yaxis: { ...axisLayout.yaxis, automargin: true, tickfont: { size: 9 } },
        ...(hasSecondaryAxis
          ? {
              yaxis2: {
                ...axisLayout.yaxis2,
                automargin: true,
                tickfont: { size: 9 },
              },
            }
          : {}),
      }
    : axisLayout
  const baseLayout = {
    colorway: BRAND_COLORWAY,
    font: {
      family: 'Inter, ui-sans-serif, system-ui, sans-serif',
      size: compact ? 10 : 11,
      color: '#423c31',
    },
    paper_bgcolor: 'rgba(0,0,0,0)',
    plot_bgcolor: 'rgba(0,0,0,0)',
    hoverlabel: {
      bgcolor: '#1d1a15',
      bordercolor: '#1d1a15',
      font: { family: 'Inter, ui-sans-serif, system-ui, sans-serif', size: 11, color: '#f5f0e4' },
    },
  }
  const layout = {
    ...baseLayout,
    ...loaded.layout,
    ...titleLayout,
    ...(fill ? { height: undefined, autosize: true } : { height }),
    ...legendLayout,
    ...marginLayout,
    ...compactLayout,
  }
  return (
    <div className="h-full w-full">
      <Suspense fallback={<div className="animate-pulse rounded-[2px] bg-surface-muted" style={{ height: fill ? '100%' : height }} />}>
        <Plot
          data={loaded.data as never}
          layout={layout as never}
          useResizeHandler
          style={{ width: '100%', height: fill ? '100%' : height }}
          config={{ displayModeBar: false, responsive: true }}
        />
      </Suspense>
    </div>
  )
}
