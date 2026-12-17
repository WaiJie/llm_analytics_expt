import clsx from 'clsx'
import type { ButtonHTMLAttributes } from 'react'
import { FOCUS_RING } from '../../lib/ui'

type Variant = 'primary' | 'ghost' | 'outline'

export function Button({
  variant = 'primary',
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      className={clsx(
        'inline-flex items-center justify-center gap-2 rounded-[3px] px-3.5 py-2 text-[13px] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50',
        FOCUS_RING,
        variant === 'primary' && 'bg-ink text-surface hover:bg-ink-soft',
        variant === 'ghost' && 'text-ink-soft hover:bg-surface-muted hover:text-ink',
        variant === 'outline' &&
          'border border-line-strong bg-surface text-ink hover:border-ink/25 hover:bg-surface-muted',
        className,
      )}
      {...props}
    />
  )
}
