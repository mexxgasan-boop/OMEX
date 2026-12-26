import { ArrowLeft, FolderOpen } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'
import { ApiError } from '../../api/client'
import type { Project } from '../../api/types'
import { describeError } from '../../i18n/errors'
import { useFormat } from '../../i18n/format'
import { DeleteButton, RenameButton } from '../../recording/actions'
import { CheckState, hasCheckState } from '../../recording/check-state'
import { MissingFile, RecordingNotes } from '../../recording/notices'
import { Player } from '../../recording/player'
import { usePlayer } from '../../recording/use-player'
import { BackendGate } from '../../shell/backend-gate'
import { Page } from '../../shell/page'
import { useBackendPort } from '../../state/backend'
import { openProject, useProject, useProjects } from '../../state/projects'
import { showRecording } from '../../state/recordings'
import { showProblem } from '../../state/toasts'
import { IconButton } from '../../ui/button'
import { Message } from '../../ui/message'
import { Panel } from '../../ui/panel'
import { StageBadge } from '../../ui/stage-badge'
import { ProjectsProblem } from '../projects-problem'
import { RecordingFacts } from './recording-facts'

export function ProjectPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const id = Number(useParams().projectId)
  const project = useProject(id)
  return (
    <Page
      title={project?.name ?? t('nav.history')}
      aside={
        project && (
          <div className="flex items-center gap-1">
            <RenameButton project={project} />
            {!project.recording.missing && (
              <IconButton
                icon={FolderOpen}
                label={t('project.showInFolder')}
                onClick={() => void showRecording(id)}
              />
            )}
            <DeleteButton project={project} onDeleted={() => void navigate('/history', { replace: true })} />
          </div>
        )
      }
    >
      <div className="flex max-w-7xl flex-col gap-4">
        <Link
          to="/history"
          draggable={false}
          className="flex items-center gap-1.5 self-start text-xs text-muted hover:text-ink"
        >
          <ArrowLeft className="size-3.5" aria-hidden />
          {t('nav.history')}
        </Link>
        <BackendGate>
          <ProjectsProblem />
          <Opened key={id} id={id} project={project} />
        </BackendGate>
      </div>
    </Page>
  )
}

function Opened({ id, project }: { id: number; project: Project | undefined }) {
  const { t } = useTranslation()
  const port = useBackendPort()
  const loaded = useProjects(({ items }) => items !== null)
  const known = project !== undefined
  // Проект, который здесь только что был, удалили на этой же странице: сейчас вместо неё откроется список.
  const [seen, setSeen] = useState(known)
  if (known && !seen) setSeen(true)

  useEffect(() => {
    if (!known) return
    openProject(id).catch((error: unknown) => {
      if (!(error instanceof ApiError)) throw error
      showProblem(describeError(t, error))
    })
  }, [id, known, t])

  if (!project || port === null) {
    return (
      loaded &&
      !seen && (
        <Message level="warning" label={t('checks.state.warning')}>
          {t('error.project_not_found')}
        </Message>
      )
    )
  }
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_18rem] items-start gap-4">
      <div className="flex min-w-0 flex-col gap-4">
        {project.recording.missing ? (
          <MissingFile project={project} />
        ) : (
          <Viewer key={port} project={project} port={port} />
        )}
        <RecordingNotes project={project} />
      </div>
      <div className="flex flex-col gap-4">
        <RecordingFacts recording={project.recording} />
        {hasCheckState(project) && (
          <Panel title={t('project.check')}>
            <div className="border-t border-line px-5 py-3">
              <CheckState project={project} />
            </div>
          </Panel>
        )}
        <Panel title={t('nav.analysis')}>
          <div className="flex flex-col items-start gap-2 border-t border-line px-5 py-3">
            <StageBadge stage={3} />
            <p className="text-xs text-muted">{t('project.analysis')}</p>
          </div>
        </Panel>
      </div>
    </div>
  )
}

function Viewer({ project, port }: { project: Project; port: number }) {
  const { t } = useTranslation()
  const format = useFormat()
  const player = usePlayer(project, port)
  const { damage } = project.recording
  return (
    <>
      <Player recording={project.recording} player={player} />
      {damage.length > 0 && (
        <Panel title={t('project.damage')} hint={t('project.damageHint')}>
          {/* Как и в самом просмотре, щелчок не забирает фокус: следующий пробел должен запустить запись. */}
          <ul className="flex flex-wrap gap-2 px-5 pb-4" onMouseDown={(event) => event.preventDefault()}>
            {damage.map(({ start_ms, end_ms }) => (
              <li key={start_ms}>
                <button
                  type="button"
                  onClick={() => player.seek(start_ms)}
                  className="rounded-md border border-line-strong bg-raised px-2 py-1 text-xs tabular-nums hover:border-faint"
                >
                  {format.time(start_ms)} – {format.time(end_ms)}
                </button>
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </>
  )
}
