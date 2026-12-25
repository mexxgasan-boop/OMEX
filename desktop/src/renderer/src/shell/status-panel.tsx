import { clsx } from 'clsx'
import { useTranslation } from 'react-i18next'
import type { BackendState } from '../../../shared/bridge'
import { useFormat } from '../i18n/format'
import { useBackend } from '../state/backend'
import { Meter } from '../ui/meter'

const DOT: Record<BackendState['phase'] | 'offline', string> = {
  ready: 'bg-good',
  starting: 'bg-warning',
  restarting: 'bg-warning',
  offline: 'bg-warning',
  failed: 'bg-critical',
  stopped: 'bg-faint',
}

export function StatusPanel() {
  const { t } = useTranslation()
  const format = useFormat()
  const { state, online, metrics } = useBackend()
  const phase = state.phase === 'ready' && !online ? 'offline' : state.phase
  const percent = (value: number | null | undefined) =>
    value == null ? '—' : format.number(value / 100, { style: 'percent' })

  return (
    <section
      aria-label={t('status.label')}
      className="flex flex-col gap-2 border-t border-line px-4 py-3 text-xs"
    >
      <Meter
        label={t('status.cpu')}
        value={metrics?.cpu_percent ?? null}
        text={percent(metrics?.cpu_percent)}
      />
      <Meter
        label={t('status.gpu')}
        value={metrics?.gpu_percent ?? null}
        text={percent(metrics?.gpu_percent)}
      />
      <p className="mt-1 flex justify-between gap-2">
        <span className="text-muted">{t('status.models')}</span>
        <span className="text-faint">{t('status.modelsValue')}</span>
      </p>
      <p className="flex justify-between gap-2" data-testid="backend-status">
        <span className="text-muted">{t('status.backend')}</span>
        <span className="flex items-center gap-1.5">
          <span className={clsx('size-1.5 rounded-full', DOT[phase])} />
          {t(`status.phase.${phase}`)}
        </span>
      </p>
      <p className="text-faint">{t('status.version', { version: __APP_VERSION__ })}</p>
    </section>
  )
}
