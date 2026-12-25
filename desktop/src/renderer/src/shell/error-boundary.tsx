import { RefreshCw } from 'lucide-react'
import { Component, type ErrorInfo, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '../ui/button'
import { StateIcon } from '../ui/state-icon'

/** Ошибка в интерфейсе не должна оставлять пустое окно: причина уходит в журнал, пользователь видит выход. */
export class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  override state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  override componentDidCatch(error: Error, { componentStack }: ErrorInfo) {
    window.mexedit.log('error', `Сбой интерфейса: ${error.stack ?? String(error)}\n${componentStack ?? ''}`)
  }

  override render() {
    return this.state.failed ? <CrashScreen /> : this.props.children
  }
}

function CrashScreen() {
  const { t } = useTranslation()
  return (
    <div role="alert" className="flex h-full flex-col items-center justify-center gap-4 p-8 text-center">
      <StateIcon level="error" label={t('checks.state.error')} className="size-8" />
      <div>
        <p className="text-base font-semibold">{t('startup.crash')}</p>
        <p className="mt-1 text-muted">{t('startup.crashHint')}</p>
      </div>
      <Button icon={RefreshCw} variant="primary" onClick={() => window.location.reload()}>
        {t('startup.reload')}
      </Button>
    </div>
  )
}
