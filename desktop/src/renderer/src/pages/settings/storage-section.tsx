import { FolderOpen, FolderPen, FolderPlus } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { STORAGE_KEYS, type StorageKey } from '../../../../shared/bridge'
import { api } from '../../api/client'
import type { FolderState } from '../../api/types'
import { useFormat } from '../../i18n/format'
import { openFolder } from '../../state/folders'
import { useLoaded } from '../../state/use-loaded'
import { Button } from '../../ui/button'
import { Panel } from '../../ui/panel'
import { StateIcon } from '../../ui/state-icon'
import { Field } from './field'
import { useAttempt, useSetting } from './use-setting'

const loadStorage = () => api((client) => client.GET('/api/storage'))

export function StorageSection() {
  const { t } = useTranslation()
  const { data, reload } = useLoaded(loadStorage)
  return (
    <Panel title={t('settings.storage.folders')}>
      {STORAGE_KEYS.map((name) => (
        <FolderField key={name} name={name} state={data?.[name] ?? null} onChanged={reload} />
      ))}
    </Panel>
  )
}

interface FolderFieldProps {
  name: StorageKey
  /** null — ещё проверяется. */
  state: FolderState | null
  onChanged: () => Promise<void>
}

function FolderField({ name, state, onChanged }: FolderFieldProps) {
  const { t } = useTranslation()
  const label = t(`settings.storage.${name}`)
  const { value: path, error, save, onReset } = useSetting('storage', name)
  const creation = useAttempt()

  async function choose() {
    const chosen = await window.mexedit.pickFolder({
      title: t('settings.storage.chooseTitle', { name: label }),
      current: path,
    })
    if (chosen === null) return
    await save(chosen)
    await onChanged()
  }

  async function create() {
    await creation.attempt(async () => {
      await api((client) => client.POST('/api/storage/{key}', { params: { path: { key: name } } }))
    })
    await onChanged()
  }

  return (
    <Field
      wide
      label={label}
      hint={path}
      error={error ?? creation.error}
      onReset={
        onReset &&
        (() => {
          onReset()
          void onChanged()
        })
      }
    >
      {() => (
        <>
          {state?.cloud && (
            <p className="flex w-full items-center gap-2 text-xs">
              <StateIcon level="warning" label={t('checks.state.warning')} />
              {t('settings.storage.cloud', { cloud: state.cloud })}
            </p>
          )}
          {state && <FolderStatus state={state} />}
          <div className="flex gap-2">
            {state?.status === 'missing' ? (
              <Button icon={FolderPlus} onClick={() => void create()}>
                {t('settings.storage.create')}
              </Button>
            ) : (
              <Button
                icon={FolderOpen}
                disabled={state?.status !== 'ready'}
                aria-label={`${t('common.open')}: ${label}`}
                onClick={() => void openFolder(name)}
              >
                {t('common.open')}
              </Button>
            )}
            <Button
              icon={FolderPen}
              aria-label={`${t('settings.storage.choose')}: ${label}`}
              onClick={() => void choose()}
            >
              {t('settings.storage.choose')}
            </Button>
          </div>
        </>
      )}
    </Field>
  )
}

function FolderStatus({ state }: { state: FolderState }) {
  const { t } = useTranslation()
  const format = useFormat()
  const text = t(`settings.storage.state.${state.status}`)
  if (state.status !== 'ready') {
    return (
      <span className="flex shrink-0 items-center gap-2 text-xs">
        <StateIcon level="error" label={t('checks.state.error')} />
        {text}
      </span>
    )
  }
  return (
    <span className="flex shrink-0 items-center gap-2 text-xs text-muted">
      <StateIcon level="ok" label={text} />
      {state.free_bytes === null
        ? text
        : t('settings.storage.free', { size: format.bytes(state.free_bytes) })}
    </span>
  )
}
