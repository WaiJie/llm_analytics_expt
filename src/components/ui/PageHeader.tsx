import type { ReactNode } from 'react'

interface PageHeaderProps {
  title: string
  description?: ReactNode
  meta?: Array<ReactNode | null | false>
  actions?: ReactNode
}

/**
 * Page-level masthead: editorial title, a serif deck line, a mono meta rail
 * and right-aligned actions, closed by a drawn hairline rule.
 */
export function PageHeader({ title, description, meta, actions }: PageHeaderProps) {
  const items = (meta ?? []).filter(Boolean) as ReactNode[]
  return (
    <header className="relative mb-6 pb-5">
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
        <div className="min-w-0 max-w-3xl">
          <h1 className="text-balance font-display text-[34px] font-semibold leading-[1.02] tracking-[-0.025em] text-ink sm:text-[42px]">
            {title}
          </h1>
          {description && (
            <p className="mt-2 max-w-2xl text-pretty font-serif text-[15px] italic leading-relaxed text-ink-soft">
              {description}
            </p>
          )}
        </div>
        {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {items.length > 0 && (
        <div className="mt-5 flex flex-wrap items-center gap-x-3 gap-y-1.5 font-mono text-[9.5px] uppercase tracking-[0.16em] text-muted">
          {items.map((item, index) => (
            <span key={index} className="flex items-center gap-3">
              {index > 0 && <span aria-hidden="true" className="h-3 w-px bg-line-strong" />}
              {item}
            </span>
          ))}
        </div>
      )}
      <span
        aria-hidden="true"
        className="absolute inset-x-0 bottom-0 h-px origin-left bg-ink/80 motion-safe:animate-rule-in"
      />
    </header>
  )
}
