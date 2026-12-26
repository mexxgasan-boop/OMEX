import { FolderSearch } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { ApiError } from '../api/client'
import type { Project } from '../api/types'
import { describeError } from '../i18n/errors'
import { relocateProject } from '../state/projects'
import { pickRecordings } from '../state/recordings'
import { showNotice, showProblem } from '../state/toasts'
import { Button } from '../ui/button'
import { Message } from '../ui/message'

/** Файл записи переместили или удалили: где он был и как указать новое место. */
export function MissingFile({ project }: { project: Project }) {
  const { t } = useTranslation()
  const { path } = project.recording

  async function relocate() {
    const [chosen] = await pickRecordings({
      title: t('recording.relocateTitle'),
      multiple: false,
      current: path,
    })
    if (chosen === undefined) return
    try {
      const others = await relocateProject(project.id, chosen)
      if (others) showNotice(t('recording.foundOthers', { count: others }))
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      showProblem(describeError(t, error))
    }
  }

  return (
    <Message
      level="error"
      label={t('checks.state.error')}
      action={
        <Button icon={FolderSearch} onClick={() => void relocate()}>
          {t('recording.relocate')}
        </Button>
      }
    >
      {t('recording.missing')}
      <span className="block text-xs text-muted">{path}</span>
    </Message>
  )
}

/** Особенности записи, о которых лучше узнать до анализа. */
export function RecordingNotes({ project }: { project: Project }) {
  const { t } = useTranslation()
  const { interrupted, audio_tracks } = project.recording
  return (
    <>
      {interrupted && (
        <Message level="warning" label={t('checks.state.warning')}>
          {t('recording.interrupted')}
        </Message>
      )}
      {audio_tracks.length === 0 && (
        <Message level="warning" label={t('checks.state.warning')}>
          {t('recording.silent')}
        </Message>
      )}
    </>
  )
}
