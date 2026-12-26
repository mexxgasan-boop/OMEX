import { Pencil, Trash2 } from 'lucide-react'
import { Dialog } from 'radix-ui'
import { useState, type SubmitEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError } from '../api/client'
import type { Project } from '../api/types'
import { describeError } from '../i18n/errors'
import { deleteProject, renameProject } from '../state/projects'
import { showProblem } from '../state/toasts'
import { Button, IconButton } from '../ui/button'
import { Confirm, DIALOG_FRAME, DIALOG_OVERLAY } from '../ui/dialog'

/** Совпадает с NAME_LENGTH в backend/src/mexedit/projects/service.py. */
const NAME_LENGTH = 200

export function RenameButton({ project }: { project: Project }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  async function save(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault()
    const name = (new FormData(event.currentTarget).get('name') as string).trim()
    try {
      if (name !== project.name) await renameProject(project.id, name)
      setOpen(false)
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      setProblem(describeError(t, error))
    }
  }

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(next) => {
        setProblem(null)
        setOpen(next)
      }}
    >
      <Dialog.Trigger asChild>
        <IconButton icon={Pencil} label={t('project.rename')} />
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className={DIALOG_OVERLAY} />
        <Dialog.Content className={DIALOG_FRAME} aria-describedby={undefined}>
          <Dialog.Title className="font-semibold">{t('project.rename')}</Dialog.Title>
          <form onSubmit={(event) => void save(event)}>
            <input
              name="name"
              aria-label={t('project.name')}
              defaultValue={project.name}
              maxLength={NAME_LENGTH}
              pattern=".*\S.*"
              required
              onFocus={({ currentTarget }) => currentTarget.select()}
              className="mt-3 h-9 w-full rounded-lg border border-line-strong bg-raised px-3 select-text"
            />
            {problem && (
              <p role="alert" className="mt-2 text-xs text-critical">
                {problem}
              </p>
            )}
            <div className="mt-5 flex justify-end gap-2">
              <Dialog.Close asChild>
                <Button>{t('common.cancel')}</Button>
              </Dialog.Close>
              <Button variant="primary" type="submit">
                {t('common.save')}
              </Button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}

/** Удаление проекта. Исходную запись MEXEDIT не трогает никогда. */
export function DeleteButton({ project, onDeleted }: { project: Project; onDeleted?: () => void }) {
  const { t } = useTranslation()

  async function remove() {
    try {
      await deleteProject(project.id)
      onDeleted?.()
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      showProblem(describeError(t, error))
    }
  }

  return (
    <Confirm
      title={t('project.deleteTitle', { name: project.name })}
      text={t('project.deleteText')}
      action={t('project.delete')}
      danger
      onConfirm={() => void remove()}
    >
      <IconButton icon={Trash2} label={t('project.delete')} />
    </Confirm>
  )
}
