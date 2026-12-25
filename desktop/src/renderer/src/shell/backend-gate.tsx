import { FolderOpen, LoaderCircle, RotateCw } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { BackendFailure } from '../../../shared/bridge'
import { describeFailure } from '../i18n/errors'
import { useBackend } from '../state/backend'
import { openFolder } from '../state/folders'
import { Button } from '../ui/button'
import { StateIcon } from '../ui/state-icon'

const SLOW_START_MS = 6000

/** Показывает содержимое, когда backend готов, а до этого — что происходит и что можно сделать. */
export function BackendGate({ children }: { children: ReactNode }) {
  const { t } = useTranslation()
  const state = useBackend((store) => store.state)
  switch (state.phase) {
    case 'ready':
      return children
    case 'failed':
      return <Failed failure={state.failure} />
    case 'restarting':
      return <Waiting text={t('startup.restarting', { attempt: state.attempt })} />
    case 'starting':
    case 'stopped':
      return <Waiting text={t('startup.starting')} />
  }
}

function Waiting({ text }: { text: string }) {
  const { t } = useTranslation()
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_START_MS)
    return () => clearTimeout(timer)
  }, [])

  return (
    <div role="status" className="flex flex-col items-center gap-4 py-32 text-center">
      <LoaderCircle className="size-6 animate-spin text-accent-ink" aria-hidden />
      <p>{text}</p>
      {slow && <p className="animate-fade text-muted">{t('startup.slow')}</p>}
    </div>
  )
}

function Failed({ failure }: { failure: BackendFailure }) {
  const { t } = useTranslation()
  const { output } = failure.details
  return (
    <div role="alert" className="mx-auto flex max-w-xl flex-col items-center gap-5 py-24 text-center">
      <StateIcon level="error" label={t('checks.state.error')} className="size-8" />
      <div>
        <p className="text-base font-semibold">{t('startup.failed')}</p>
        <p className="mt-1.5 break-words text-muted select-text">{describeFailure(t, failure)}</p>
      </div>
      <div className="flex flex-wrap justify-center gap-2">
        <Button icon={RotateCw} variant="primary" onClick={() => void window.mexedit.backend.restart()}>
          {t('startup.again')}
        </Button>
        <Button icon={FolderOpen} onClick={() => void openFolder('logs')}>
          {t('settings.diagnostics.openLogs')}
        </Button>
        {failure.code.startsWith('database') && (
          <Button icon={FolderOpen} onClick={() => void openFolder('data')}>
            {t('settings.diagnostics.openData')}
          </Button>
        )}
      </div>
      {typeof output === 'string' && (
        <figure className="w-full text-left">
          <figcaption className="mb-1.5 text-xs text-muted">{t('startup.output')}</figcaption>
          <pre className="max-h-48 overflow-auto rounded-lg border border-line bg-panel p-3 font-mono text-xs whitespace-pre-wrap select-text">
            {output}
          </pre>
        </figure>
      )}
    </div>
  )
}
