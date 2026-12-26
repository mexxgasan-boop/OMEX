import { clsx } from 'clsx'
import type { LucideIcon } from 'lucide-react'
import type { ComponentProps } from 'react'

const VARIANTS = {
  primary: 'bg-accent text-white hover:bg-accent-hover',
  secondary: 'border border-line-strong bg-raised text-ink hover:border-faint',
  ghost: 'text-muted hover:bg-raised hover:text-ink',
  danger: 'border border-critical/50 bg-critical-soft text-ink hover:border-critical',
}

interface ButtonProps extends ComponentProps<'button'> {
  variant?: keyof typeof VARIANTS
  icon?: LucideIcon
  /** Действие выполняется: повторное нажатие не нужно. */
  busy?: boolean
}

export function Button({
  variant = 'secondary',
  icon: Icon,
  busy = false,
  className,
  children,
  disabled,
  ...rest
}: ButtonProps) {
  return (
    <button
      type="button"
      disabled={disabled === true || busy}
      className={clsx(
        'inline-flex h-8 shrink-0 items-center justify-center gap-2 rounded-lg px-3 font-medium whitespace-nowrap transition-colors',
        'disabled:cursor-default disabled:opacity-50',
        VARIANTS[variant],
        className,
      )}
      {...rest}
    >
      {Icon && <Icon className={clsx('size-4 shrink-0', busy && 'animate-spin')} aria-hidden />}
      {children}
    </button>
  )
}

interface IconButtonProps extends Omit<ComponentProps<'button'>, 'children'> {
  icon: LucideIcon
  /** Подпись для экранного диктора и подсказка при наведении. */
  label: string
}

export function IconButton({ icon: Icon, label, className, ...rest }: IconButtonProps) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      className={clsx(
        'inline-flex size-7 shrink-0 items-center justify-center rounded-md text-faint transition-colors hover:bg-raised hover:text-ink',
        className,
      )}
      {...rest}
    >
      <Icon className="size-3.5" aria-hidden />
    </button>
  )
}
