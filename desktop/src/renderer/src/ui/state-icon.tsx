import { clsx } from 'clsx'
import { CircleAlert, CircleCheck, TriangleAlert } from 'lucide-react'

export type StateLevel = 'ok' | 'warning' | 'error'

const LOOKS = {
  ok: { icon: CircleCheck, color: 'text-good' },
  warning: { icon: TriangleAlert, color: 'text-warning' },
  error: { icon: CircleAlert, color: 'text-critical' },
}

/** Состояние передаётся формой и подписью, а не только цветом. */
export function StateIcon({
  level,
  label,
  className,
}: {
  level: StateLevel
  label: string
  className?: string
}) {
  const { icon: Icon, color } = LOOKS[level]
  return <Icon className={clsx('size-4 shrink-0', color, className)} role="img" aria-label={label} />
}
