import { FolderOpen } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import type { Project } from '../../api/types'
import { useFormat } from '../../i18n/format'
import { DeleteButton, RenameButton } from '../../recording/actions'
import { Cover } from '../../recording/cover'
import { MissingFile } from '../../recording/notices'
import { RecordingSummary } from '../../recording/summary'
import { BackendGate } from '../../shell/backend-gate'
import { Page } from '../../shell/page'
import { useProjects } from '../../state/projects'
import { showRecording } from '../../state/recordings'
import { IconButton } from '../../ui/button'
import { Panel } from '../../ui/panel'
import { ProjectsProblem } from '../projects-problem'

export function HistoryPage() {
  const { t } = useTranslation()
  return (
    <Page title={t('nav.history')}>
      <div className="flex max-w-5xl flex-col gap-6">
        <BackendGate>
          <ProjectsProblem />
          <List />
        </BackendGate>
      </div>
    </Page>
  )
}

function List() {
  const { t } = useTranslation()
  const projects = useProjects(({ items }) => items)
  if (!projects) return null
  return (
    <Panel title={t('history.title')} hint={t('history.hint')}>
      {projects.length === 0 && (
        <p className="border-t border-line px-5 py-6 text-muted">{t('history.empty')}</p>
      )}
      <ul>
        {projects.map((project) => (
          <Row key={project.id} project={project} />
        ))}
      </ul>
    </Panel>
  )
}

function Row({ project }: { project: Project }) {
  const { t } = useTranslation()
  const format = useFormat()
  const { id, name, recording, created_at, clips } = project
  return (
    <li className="border-t border-line px-5 py-3" data-project={id}>
      <div className="flex items-center gap-4">
        <Link to={`/history/${id}`} draggable={false} tabIndex={-1} aria-hidden>
          <Cover project={project} className="w-28" />
        </Link>
        <div className="min-w-0 flex-1">
          <Link
            to={`/history/${id}`}
            draggable={false}
            className="block truncate font-medium hover:text-accent-ink"
          >
            {name}
          </Link>
          <RecordingSummary recording={recording} />
          <p className="text-xs text-faint">
            {t('history.added', { date: format.date(created_at) })}
            {clips > 0 && ` · ${t('home.clips', { count: clips })}`}
          </p>
        </div>
        <RenameButton project={project} />
        {!recording.missing && (
          <IconButton
            icon={FolderOpen}
            label={t('project.showInFolder')}
            onClick={() => void showRecording(id)}
          />
        )}
        <DeleteButton project={project} />
      </div>
      {recording.missing && (
        <div className="mt-3">
          <MissingFile project={project} />
        </div>
      )}
    </li>
  )
}
