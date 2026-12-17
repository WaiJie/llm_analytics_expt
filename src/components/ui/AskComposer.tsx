import { ArrowUp } from 'lucide-react'
import { FOCUS_RING } from '../../lib/ui'

interface AskComposerProps {
  value: string
  onChange: (value: string) => void
  onSubmit: (question: string) => void
  busy?: boolean
  readOnly?: boolean
  placeholder: string
  ariaLabel: string
}

/** Shared ask bar for the dashboard and the Ask AI landing state. */
export function AskComposer({
  value,
  onChange,
  onSubmit,
  busy = false,
  readOnly = false,
  placeholder,
  ariaLabel,
}: AskComposerProps) {
  const canSend = Boolean(value.trim()) && !busy

  return (
    <form
      className="flex items-end gap-2 rounded-[2px] border border-ink/70 bg-surface px-2 py-1.5 shadow-card transition-[border-color,box-shadow] duration-200 focus-within:border-accent focus-within:shadow-pop focus-within:ring-2 focus-within:ring-accent/15"
      onSubmit={(event) => {
        event.preventDefault()
        if (canSend) onSubmit(value)
      }}
    >
      <textarea
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === 'Enter' && !event.shiftKey) {
            event.preventDefault()
            if (canSend) onSubmit(value)
          }
        }}
        rows={1}
        readOnly={readOnly}
        placeholder={placeholder}
        aria-label={ariaLabel}
        className="max-h-40 min-h-8 flex-1 resize-none bg-transparent px-1.5 py-1.5 font-serif text-[16px] leading-snug text-ink outline-none placeholder:italic placeholder:text-muted sm:text-[15px]"
      />
      <button
        type="submit"
        disabled={!canSend}
        aria-label="Send message"
        className={`grid h-8 w-8 shrink-0 place-items-center rounded-[2px] bg-brand text-sidebar transition-colors hover:bg-sidebar-accent disabled:cursor-not-allowed disabled:bg-surface-muted disabled:text-muted ${FOCUS_RING}`}
      >
        <ArrowUp size={16} strokeWidth={2.2} />
      </button>
    </form>
  )
}
