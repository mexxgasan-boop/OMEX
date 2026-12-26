import { clsx } from 'clsx'
import type { ComponentType } from 'react'
import type { Stage } from '../../features'
import { StageBadge } from '../../ui/stage-badge'

interface StartCardProps {
  icon: ComponentType<{ className?: string }>
  title: string
  text: string
}

const FRAME = 'flex flex-col rounded-xl border p-5 text-left'

/** Главное действие приложения. */
export function StartButton({ icon: Icon, title, text, onClick }: StartCardProps & { onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={clsx(FRAME, 'border-accent bg-accent-soft transition-colors hover:border-accent-ink')}
    >
      <Icon className="size-8 text-accent-ink" />
      <span className="mt-5 text-lg font-semibold">{title}</span>
      <span className="mt-1 text-muted">{text}</span>
    </button>
  )
}

/** Будущее действие. Это не кнопка: нажимать нечего, пока функции нет. */
export function StartCard({ icon: Icon, title, text, stage }: StartCardProps & { stage: Stage }) {
  return (
    <article className={clsx(FRAME, 'border-line bg-panel')}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <Icon className="size-6 text-faint" />
        <StageBadge stage={stage} />
      </div>
      <h2 className="mt-5 font-semibold text-muted">{title}</h2>
      <p className="mt-1 text-faint">{text}</p>
    </article>
  )
}
