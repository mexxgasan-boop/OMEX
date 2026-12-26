import { LoaderCircle, RotateCw, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import type { Project } from '../../api/types'
import { describeError } from '../../i18n/errors'
import { DeleteButton } from '../../recording/actions'
import { CheckState } from '../../recording/check-state'
import { Cover } from '../../recording/cover'
import { MissingFile, RecordingNotes } from '../../recording/notices'
import { RecordingSummary } from '../../recording/summary'
import { addRecordings, dismissImport, type Import } from '../../state/imports'
import { Button, IconButton } from '../../ui/button'
import { StateIcon } from '../../ui/state-icon'

/** Файл, который сейчас добавляется или не подошёл. */
export function ImportRow({ item: { path, state, error } }: { item: Import }) {
  const { t } = useTranslation()
  const name = path.split(/[\\/]/).at(-1)
  return (
    <li className="flex min-h-16 items-center gap-4 border-t border-line px-5 py-3">
      {error ? (
        <StateIcon level="error" label={t('checks.state.error')} className="size-5" />
      ) : (
        <LoaderCircle className="size-5 shrink-0 animate-spin text-accent-ink" aria-hidden />
      )}
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium" title={path}>
          {name}
        </p>
        <p role={error ? 'alert' : 'status'} className="text-xs break-words text-muted">
          {error ? describeError(t, error) : t(state === 'waiting' ? 'upload.waiting' : 'upload.reading')}
        </p>
      </div>
      {error && (
        <>
          <Button icon={RotateCw} onClick={() => addRecordings([path])}>
            {t('common.retry')}
          </Button>
          <IconButton icon={X} label={t('upload.dismiss')} onClick={() => dismissImport(path)} />
        </>
      )}
    </li>
  )
}

/** Добавленная запись: что это за файл, как идёт его проверка и что с ним можно сделать. */
export function QueueRow({ project }: { project: Project }) {
  const { id, name, recording } = project
  return (
    <li className="flex gap-4 border-t border-line px-5 py-4" data-project={id}>
      <Link to={`/history/${id}`} draggable={false} tabIndex={-1} aria-hidden className="self-start">
        <Cover project={project} className="w-40" />
      </Link>
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div className="flex items-start gap-3">
          <div className="min-w-0 flex-1">
            <Link
              to={`/history/${id}`}
              draggable={false}
              className="block truncate font-medium hover:text-accent-ink"
            >
              {name}
            </Link>
            <RecordingSummary recording={recording} />
          </div>
          <DeleteButton project={project} />
        </div>
        {recording.missing && <MissingFile project={project} />}
        <RecordingNotes project={project} />
        <CheckState project={project} />
      </div>
    </li>
  )
}
