import { Hammer } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import type { Stage } from '../features'

/** Честная пометка: функция ещё не сделана, и вот когда она появится. */
export function StageBadge({ stage }: { stage: Stage }) {
  const { t } = useTranslation()
  return (
    <span className="inline-flex h-6 items-center gap-1.5 rounded-md border border-line-strong px-2 text-xs whitespace-nowrap text-muted">
      <Hammer className="size-3.5" aria-hidden />
      {t('stage.inDevelopment', { stage })}
    </span>
  )
}
