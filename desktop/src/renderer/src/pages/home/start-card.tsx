import { clsx } from 'clsx'
import type { ComponentType } from 'react'
import type { Stage } from '../../features'
import { StageBadge } from '../../ui/stage-badge'

interface StartCardProps {
  icon: ComponentType<{ className?: string }>
  title: string
  text: string
  stage: Stage
  large?: boolean
}

/** Будущее действие. Это не кнопка: нажимать нечего, пока функции нет. */
export function StartCard({ icon: Icon, title, text, stage, large = false }: StartCardProps) {
  return (
    <article className="flex flex-col rounded-xl border border-line bg-panel p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <Icon className={clsx('text-faint', large ? 'size-8' : 'size-6')} />
        <StageBadge stage={stage} />
      </div>
      <h2 className={clsx('mt-5 font-semibold text-muted', large && 'text-lg')}>{title}</h2>
      <p className="mt-1 text-faint">{text}</p>
    </article>
  )
}
