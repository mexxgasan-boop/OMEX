import { useTranslation } from 'react-i18next'
import { describeError } from '../i18n/errors'
import { loadProjects, useProjects } from '../state/projects'
import { Button } from '../ui/button'
import { Message } from '../ui/message'

/** Список проектов не загрузился: почему и как повторить. */
export function ProjectsProblem() {
  const { t } = useTranslation()
  const error = useProjects((store) => store.error)
  if (!error) return null
  return (
    <Message
      level="error"
      label={t('checks.state.error')}
      action={<Button onClick={() => void loadProjects()}>{t('common.retry')}</Button>}
    >
      {describeError(t, error)}
    </Message>
  )
}
