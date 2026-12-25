import { clsx } from 'clsx'
import { Check } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { CURRENT_STAGE, type SectionId, type Stage } from '../features'
import { Page } from '../shell/page'
import { StageBadge } from '../ui/stage-badge'

const STAGES: readonly Stage[] = [1, 2, 3, 4, 5, 6, 7, 8, 9]

interface PlannedPageProps {
  section: Exclude<SectionId, 'home' | 'settings'>
  stage: Stage
}

/** Раздел, которого ещё нет: говорит об этом прямо и рассказывает, что и когда появится. */
export function PlannedPage({ section, stage }: PlannedPageProps) {
  const { t } = useTranslation()
  const items = t(`planned.section.${section}`, { returnObjects: true })
  return (
    <Page title={t(`nav.${section}`)}>
      <div className="max-w-2xl">
        <StageBadge stage={stage} />
        <h2 className="mt-4 text-xl font-semibold">{t('planned.title')}</h2>
        <p className="mt-1.5 text-muted">
          {t('planned.when', { stage, name: t(`planned.stageName.${stage}`) })}
        </p>

        <h3 className="mt-10 font-semibold">{t('planned.what')}</h3>
        <ul className="mt-3 divide-y divide-line rounded-xl border border-line bg-panel">
          {items.map((item) => (
            <li key={item} className="px-5 py-3">
              {item}
            </li>
          ))}
        </ul>

        <h3 className="mt-10 font-semibold">{t('planned.stages')}</h3>
        <ol className="mt-3 grid grid-cols-3 gap-2">
          {STAGES.map((number) => (
            <li
              key={number}
              aria-current={number === CURRENT_STAGE ? 'step' : undefined}
              className={clsx(
                'flex items-center gap-2.5 rounded-lg border px-3 py-2',
                number === stage ? 'border-accent-hover bg-accent-soft' : 'border-line bg-panel',
              )}
            >
              <span className="w-3 text-center font-semibold text-faint">
                {number < CURRENT_STAGE ? <Check className="size-3.5 text-good" aria-hidden /> : number}
              </span>
              <span className="min-w-0 flex-1">{t(`planned.stageName.${number}`)}</span>
              {number === CURRENT_STAGE && (
                <span className="text-xs text-accent-ink">{t('planned.current')}</span>
              )}
            </li>
          ))}
        </ol>
      </div>
    </Page>
  )
}
