import { FilePlus, Upload } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { BackendGate } from '../../shell/backend-gate'
import { Page } from '../../shell/page'
import { addRecordings, useImports } from '../../state/imports'
import { useProjects } from '../../state/projects'
import { pickRecordings } from '../../state/recordings'
import { Button } from '../../ui/button'
import { Panel } from '../../ui/panel'
import { StageBadge } from '../../ui/stage-badge'
import { ProjectsProblem } from '../projects-problem'
import { ImportRow, QueueRow } from './rows'

export function UploadPage() {
  const { t } = useTranslation()
  return (
    <Page title={t('nav.upload')}>
      <div className="flex max-w-5xl flex-col gap-6">
        <BackendGate>
          <DropArea />
          <ProjectsProblem />
          <Queue />
        </BackendGate>
      </div>
    </Page>
  )
}

function DropArea() {
  const { t } = useTranslation()

  async function choose() {
    addRecordings(await pickRecordings({ title: t('upload.choose'), multiple: true }))
  }

  return (
    <section
      aria-label={t('upload.add')}
      className="flex items-center gap-5 rounded-xl border border-dashed border-line-strong bg-panel px-8 py-7"
    >
      <Upload className="size-8 shrink-0 text-accent-ink" aria-hidden />
      <div className="min-w-0 flex-1">
        <h2 className="text-base font-semibold">{t('upload.title')}</h2>
        <p className="mt-1 text-muted">{t('upload.text')}</p>
      </div>
      <Button variant="primary" icon={FilePlus} onClick={() => void choose()}>
        {t('upload.choose')}
      </Button>
    </section>
  )
}

/** Записи, которые ещё не прошли AI-анализ. */
function Queue() {
  const { t } = useTranslation()
  const imports = useImports(({ items }) => items)
  const projects = useProjects(({ items }) => items)
  if (!projects) return null
  return (
    <Panel
      title={t('upload.queue')}
      aside={
        <span className="flex items-center gap-2.5 text-xs text-muted">
          {t('upload.analysis')}
          <StageBadge stage={3} />
        </span>
      }
    >
      {imports.length === 0 && projects.length === 0 && (
        <p className="border-t border-line px-5 py-6 text-muted">{t('upload.empty')}</p>
      )}
      <ul>
        {imports.map((item) => (
          <ImportRow key={item.path} item={item} />
        ))}
        {projects.map((project) => (
          <QueueRow key={project.id} project={project} />
        ))}
      </ul>
    </Panel>
  )
}
