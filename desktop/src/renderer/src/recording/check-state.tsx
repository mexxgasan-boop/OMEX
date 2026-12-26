import { RotateCw, X } from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { Job, Project } from '../api/types'
import { useFormat } from '../i18n/format'
import { cancelJob, resumeJob } from '../state/projects'
import { Button } from '../ui/button'
import { Progress } from '../ui/progress'
import { StateIcon, type StateLevel } from '../ui/state-icon'

/** Пропавший файл не проверить: о нём говорит отдельное сообщение. */
export const hasCheckState = ({ check, recording }: Project) =>
  check !== null && (!recording.missing || check.status === 'completed')

/** Ход и итог проверки записи на повреждения. */
export function CheckState({ project }: { project: Project }) {
  const { t } = useTranslation()
  const { check, recording } = project
  if (!check || !hasCheckState(project)) return null

  switch (check.status) {
    case 'queued':
    case 'paused':
      return (
        <Line action={<CancelButton job={check} />}>
          <span className="text-muted">{t('recording.check.queued')}</span>
        </Line>
      )
    case 'running':
      return <Running job={check} />
    case 'cancelled':
      return (
        <Line
          level="warning"
          action={
            <Button icon={RotateCw} onClick={() => void resumeJob(check.id)}>
              {t('recording.check.resume')}
            </Button>
          }
        >
          {t('recording.check.cancelled')}
        </Line>
      )
    case 'failed':
      return (
        <Line
          level="error"
          action={
            <Button icon={RotateCw} onClick={() => void resumeJob(check.id)}>
              {t('common.retry')}
            </Button>
          }
        >
          {t(`recording.check.failure.${failure(check.error_code)}`)}
        </Line>
      )
    case 'completed':
      return recording.damage.length ? (
        <Line level="warning">{t('recording.check.damaged', { count: recording.damage.length })}</Line>
      ) : (
        <Line level="ok">{t('recording.check.good')}</Line>
      )
  }
}

const failure = (code: string | null) =>
  code === 'source_missing' || code === 'ffmpeg_missing' ? code : 'other'

function Running({ job }: { job: Job }) {
  const { t } = useTranslation()
  const format = useFormat()
  const label = t('recording.check.running')
  return (
    <div className="flex items-center gap-3">
      <div className="min-w-0 flex-1">
        <p className="mb-1.5 flex justify-between gap-3 text-xs">
          <span className="truncate">{label}</span>
          <span className="shrink-0 text-muted tabular-nums">
            {format.number(Math.floor(job.progress * 100) / 100, { style: 'percent' })}
            {job.eta_seconds !== null && ` · ${t('recording.left', { time: format.wait(job.eta_seconds) })}`}
          </span>
        </p>
        <Progress label={label} value={job.progress} />
      </div>
      <CancelButton job={job} />
    </div>
  )
}

function CancelButton({ job }: { job: Job }) {
  const { t } = useTranslation()
  return (
    <Button icon={X} variant="ghost" onClick={() => void cancelJob(job.id)}>
      {t('common.cancel')}
    </Button>
  )
}

function Line({ level, children, action }: { level?: StateLevel; children: ReactNode; action?: ReactNode }) {
  const { t } = useTranslation()
  return (
    <div className="flex min-h-8 items-center gap-2">
      {level && <StateIcon level={level} label={t(`checks.state.${level}`)} />}
      <span className="min-w-0 flex-1 text-xs break-words">{children}</span>
      {action}
    </div>
  )
}
