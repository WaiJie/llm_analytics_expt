import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { ChevronDown, Wrench } from 'lucide-react'
import type { ChatMessage, ToolStep } from '../lib/types'
import { ArtifactView } from './ArtifactView'
import { ReasoningDisclosure } from './ReasoningDisclosure'
import { ToolStepCard } from './ToolStepCard'

function ToolStepsGroup({
  steps,
  defaultOpen = false,
}: {
  steps: ToolStep[]
  defaultOpen?: boolean
}) {
  const [open, setOpen] = useState(defaultOpen)
  useEffect(() => {
    if (defaultOpen) setOpen(true)
  }, [defaultOpen])
  if (steps.length === 0) return null
  const failed = steps.filter((step) => step.status === 'error').length
  const duration = steps.reduce((total, step) => total + step.duration_ms, 0)
  return (
    <details
      className="group mb-3 rounded-[2px] border border-line bg-surface/60"
      open={open}
      onToggle={(event) => setOpen((event.currentTarget as HTMLDetailsElement).open)}
    >
      <summary className="flex cursor-pointer items-center gap-2 px-3 py-2 font-mono text-[9.5px] uppercase tracking-[0.1em] text-muted transition-colors hover:text-ink">
        <Wrench size={12} className="text-accent" />
        Used {steps.length} tool{steps.length === 1 ? '' : 's'}
        {failed > 0 && <span className="text-rose-600">· {failed} failed</span>}
        {duration > 0 && <span className="text-muted">· {Math.round(duration)} ms</span>}
        <ChevronDown size={13} className="ml-auto transition-transform group-open:rotate-180" />
      </summary>
      <div className="space-y-2 border-t border-line px-3 py-2">
        {steps.map((step) => (
          <ToolStepCard
            key={step.id}
            step={step}
            defaultOpen={defaultOpen && Boolean((step.args ?? {}).sql)}
          />
        ))}
      </div>
    </details>
  )
}

function Inline({ text }: { text: string }) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
  return (
    <>
      {parts.map((part, i) => {
        if (part.startsWith('**') && part.endsWith('**')) {
          return (
            <strong key={i} className="font-semibold text-ink">
              {part.slice(2, -2)}
            </strong>
          )
        }
        if (part.startsWith('`') && part.endsWith('`')) {
          return (
            <code
              key={i}
              className="rounded-[2px] bg-accent-soft px-1 py-0.5 font-mono text-[0.85em] text-accent"
            >
              {part.slice(1, -1)}
            </code>
          )
        }
        return <span key={i}>{part}</span>
      })}
    </>
  )
}

function isRow(line: string): boolean {
  return /^\s*\|.*\|\s*$/.test(line)
}

function isSeparator(line: string): boolean {
  return /^\s*\|(?:\s*:?-{3,}:?\s*\|)+\s*$/.test(line)
}

function splitRow(line: string): string[] {
  return line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((cell) => cell.trim())
}

/** Turn loose single-line or dash-prefixed tables into standard markdown rows. */
function normalizeTables(text: string): string {
  const lines = text.split('\n')
  const out: string[] = []
  let i = 0
  while (i < lines.length) {
    const line = lines[i]
    let separator = -1
    for (let j = i + 1; j < Math.min(i + 3, lines.length); j++) {
      if (/-{3,}/.test(lines[j]) && /[|\t]/.test(lines[j])) {
        separator = j
        break
      }
    }

    const headerCells = line.split(/[|\t]/).map((c) => c.trim()).filter(Boolean)
    if (separator < 0 || headerCells.length < 2) {
      out.push(line)
      i++
      continue
    }

    const tokens: string[] = []
    let last = separator
    for (let j = separator; j < lines.length; j++) {
      const candidate = lines[j]
      if (!candidate.includes('|') && !candidate.includes('\t')) {
        if (j === separator) continue
        break
      }
      tokens.push(
        ...candidate.replace(/-{3,}/g, ' ').split(/[|\t]/).map((c) => c.trim()).filter(Boolean),
      )
      last = j
    }

    const columns = headerCells.length
    out.push(`| ${headerCells.join(' | ')} |`)
    out.push(`| ${Array(columns).fill('---').join(' | ')} |`)
    for (let r = 0; r + columns <= tokens.length; r += columns) {
      out.push(`| ${tokens.slice(r, r + columns).join(' | ')} |`)
    }
    i = last + 1
  }
  return out.join('\n')
}

/** Renders paragraphs and any markdown tables the model writes in its answer. */
function renderContent(text: string, streaming?: boolean): ReactNode[] {
  const lines = normalizeTables(text).split('\n')
  const blocks: ReactNode[] = []
  let paragraph: string[] = []
  let key = 0

  const flush = () => {
    if (!paragraph.length) return
    blocks.push(
      <p key={key++} className="mb-3 max-w-[68ch] text-pretty font-serif text-[15px] leading-[1.75] last:mb-0">
        <Inline text={paragraph.join(' ')} />
      </p>,
    )
    paragraph = []
  }

  let i = 0
  while (i < lines.length) {
    const line = lines[i]
    if (isRow(line) && i + 1 < lines.length && isSeparator(lines[i + 1])) {
      flush()
      const header = splitRow(line)
      i += 2
      const body: string[][] = []
      while (i < lines.length && isRow(lines[i])) {
        body.push(splitRow(lines[i]))
        i++
      }
      blocks.push(
        <div key={key++} className="my-3 overflow-x-auto rounded-[2px] border border-line">
          <table className="w-full text-left text-xs">
            <thead className="bg-surface-muted/70">
              <tr>
                {header.map((cell, j) => (
                  <th
                    key={j}
                    className="whitespace-nowrap px-3 py-2 font-mono text-[10px] font-medium uppercase tracking-[0.1em] text-muted"
                  >
                    <Inline text={cell} />
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {body.map((row, r) => (
                <tr
                  key={r}
                  className="border-t border-line text-ink-soft transition-colors hover:bg-surface-muted/50"
                >
                  {row.map((cell, c) => (
                    <td key={c} className="whitespace-nowrap px-3 py-2">
                      <Inline text={cell} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      )
      continue
    }
    if (!line.trim()) {
      flush()
      i++
      continue
    }
    paragraph.push(line)
    i++
  }
  flush()

  if (streaming && text.trim()) {
    blocks.push(
      <span
        key={key++}
        className="ml-0.5 inline-block h-3.5 w-1 animate-pulse rounded-sm bg-brand align-middle"
      />,
    )
  }
  if (!text.trim() && streaming) {
    blocks.push(
      <p key={key++} className="flex items-center gap-2 text-muted">
        <span className="h-1.5 w-1.5 animate-pulse rounded-sm bg-brand" />
        Working through the data…
      </p>,
    )
  }
  return blocks
}

export function MessageItem({
  message,
  streaming,
  defaultOpenSteps,
}: {
  message: ChatMessage
  streaming?: boolean
  defaultOpenSteps?: boolean
}) {
  if (message.role === 'user') {
    return (
      <div className="flex justify-end py-4">
        <div className="max-w-[85%] rounded-[3px] bg-ink px-4 py-3 text-[13px] leading-relaxed text-surface">
          <Inline text={message.content} />
        </div>
      </div>
    )
  }

  return (
    <div className="py-4">
      <ReasoningDisclosure text={message.reasoning} />

      {message.steps && (
        <ToolStepsGroup steps={message.steps} defaultOpen={defaultOpenSteps} />
      )}

      <div className="text-[13.5px] leading-[1.7] text-ink-soft">
        {renderContent(message.content, streaming)}
      </div>

      {message.artifacts && message.artifacts.length > 0 && (
        <div className="mt-3">
          {message.artifacts.map((artifact, i) => (
            <ArtifactView key={i} artifact={artifact} />
          ))}
        </div>
      )}
    </div>
  )
}
