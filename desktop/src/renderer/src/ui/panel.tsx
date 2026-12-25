import { clsx } from 'clsx'
import { useId, type ReactNode } from 'react'

interface PanelProps {
  title: string
  /** Кнопки или сведения справа от заголовка. */
  aside?: ReactNode
  hint?: string | undefined
  children: ReactNode
  className?: string
}

export function Panel({ title, aside, hint, children, className }: PanelProps) {
  const id = useId()
  return (
    <section aria-labelledby={id} className={clsx('rounded-xl border border-line bg-panel', className)}>
      <header className="flex min-h-13 items-center gap-3 px-5 py-2.5">
        <div className="min-w-0 flex-1">
          <h2 id={id} className="font-semibold">
            {title}
          </h2>
          {hint && <p className="text-xs text-muted">{hint}</p>}
        </div>
        {aside}
      </header>
      {children}
    </section>
  )
}
