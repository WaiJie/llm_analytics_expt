import clsx from 'clsx'
import type { HTMLAttributes } from 'react'

export function Badge({ className, ...props }: HTMLAttributes<HTMLSpanElement>) {
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1 rounded-[2px] border border-line-strong px-1.5 py-0.5 font-mono text-[9.5px] uppercase tracking-[0.1em] text-muted',
        className,
      )}
      {...props}
    />
  )
}
