import { Brain, ChevronDown } from 'lucide-react'

export function ReasoningDisclosure({ text }: { text?: string }) {
  if (!text || !text.trim()) return null
  return (
    <details className="group mb-3 rounded-[2px] border border-line bg-surface-muted/50">
      <summary className="flex cursor-pointer items-center gap-2 px-3 py-2 font-mono text-[9.5px] uppercase tracking-[0.1em] text-muted transition-colors hover:text-ink">
        <Brain size={13} className="text-accent" />
        Thinking
        <ChevronDown size={13} className="ml-auto transition-transform group-open:rotate-180" />
      </summary>
      <div className="whitespace-pre-wrap border-t border-line px-3 py-3 text-xs leading-relaxed text-ink-soft">
        {text}
      </div>
    </details>
  )
}
