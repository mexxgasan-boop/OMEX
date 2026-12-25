import type { ReactNode } from 'react'
import { StateIcon, type StateLevel } from './state-icon'

interface MessageProps {
  level: StateLevel
  /** Что значит значок: для экранного диктора. */
  label: string
  children: ReactNode
  action?: ReactNode
}

/** Сообщение внутри страницы: ошибка загрузки, предупреждение. */
export function Message({ level, label, children, action }: MessageProps) {
  return (
    <div
      role={level === 'error' ? 'alert' : 'status'}
      className="flex items-center gap-3 rounded-lg border border-line bg-raised px-4 py-3"
    >
      <StateIcon level={level} label={label} />
      <div className="min-w-0 flex-1 break-words">{children}</div>
      {action}
    </div>
  )
}
