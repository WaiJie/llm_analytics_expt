import type { ReactNode } from 'react'

/** Small mono section label with a leading mustard rule and an optional trailing note. */
export function SectionLabel({ children, aside }: { children: ReactNode; aside?: ReactNode }) {
  return (
    <div className="mb-3 flex items-center gap-2.5">
      <span aria-hidden="true" className="h-px w-5 bg-accent" />
      <span className="font-mono text-[9.5px] font-medium uppercase tracking-[0.2em] text-ink-soft">
        {children}
      </span>
      {aside && (
        <span className="ml-auto font-mono text-[9.5px] uppercase tracking-[0.16em] text-muted">
          {aside}
        </span>
      )}
    </div>
  )
}
