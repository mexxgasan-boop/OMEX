import { clsx } from 'clsx'
import { Check, Info, RotateCcw } from 'lucide-react'
import { AlertDialog } from 'radix-ui'
import { useState, type ComponentType, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate, NavLink, useParams } from 'react-router'
import { ApiError } from '../../api/client'
import type { SectionName, SettingsView } from '../../api/types'
import { describeError } from '../../i18n/errors'
import { BackendGate } from '../../shell/backend-gate'
import { Page } from '../../shell/page'
import { useSettings } from '../../state/settings'
import { showProblem } from '../../state/toasts'
import { Button } from '../../ui/button'
import { Message } from '../../ui/message'
import { AiSection } from './ai-section'
import { DiagnosticsSection } from './diagnostics-section'
import { InterfaceSection } from './interface-section'
import { LiveSection } from './live-section'
import { PerformanceSection } from './performance-section'
import { StorageSection } from './storage-section'
import { SettingsContext } from './use-setting'
import { VideoSection } from './video-section'

type TabId = SectionName | 'diagnostics'

const TABS: Record<TabId, ComponentType> = {
  storage: StorageSection,
  video: VideoSection,
  ai: AiSection,
  live: LiveSection,
  performance: PerformanceSection,
  interface: InterfaceSection,
  diagnostics: DiagnosticsSection,
}

/** Разделы, значения которых пока только сохраняются: об этом сказано прямо на странице. */
const NOTES = ['storage', 'video', 'ai', 'live', 'performance'] as const

const isTab = (value: string | undefined): value is TabId => value !== undefined && value in TABS

export function SettingsPage() {
  const { t } = useTranslation()
  const { tab } = useParams()
  if (!isTab(tab)) return <Navigate to="/settings/storage" replace />
  return (
    <Page
      title={t('nav.settings')}
      aside={
        <>
          <SavedMark />
          {tab !== 'diagnostics' && <ResetSection key={tab} section={tab} />}
        </>
      }
    >
      <div className="flex max-w-6xl gap-8">
        <nav aria-label={t('settings.sections')} className="sticky top-0 -ml-3 w-44 shrink-0 self-start">
          <ul className="flex flex-col gap-0.5">
            {(Object.keys(TABS) as TabId[]).map((id) => (
              <li key={id}>
                <NavLink
                  to={`/settings/${id}`}
                  replace
                  draggable={false}
                  className={({ isActive }) =>
                    clsx(
                      'flex h-8 items-center rounded-lg px-3 transition-colors',
                      isActive ? 'bg-raised font-medium text-ink' : 'text-muted hover:text-ink',
                    )
                  }
                >
                  {t(`settings.${id}.title`)}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="flex min-w-0 flex-1 flex-col gap-4">
          <BackendGate>
            <Loaded>{(view) => <Section key={tab} tab={tab} view={view} />}</Loaded>
          </BackendGate>
        </div>
      </div>
    </Page>
  )
}

/** Отдельной кнопки «Сохранить» нет: каждое изменение записывается сразу, и это видно. */
function SavedMark() {
  const { t } = useTranslation()
  const [initial] = useState(() => useSettings.getState().saves)
  const saves = useSettings((store) => store.saves)
  return (
    <span role="status">
      {saves > initial && (
        <span key={saves} className="flex animate-saved items-center gap-1.5 text-xs text-muted">
          <Check className="size-3.5 text-good" aria-hidden />
          {t('settings.saved')}
        </span>
      )}
    </span>
  )
}

function Loaded({ children }: { children: (view: SettingsView) => ReactNode }) {
  const { t } = useTranslation()
  const { view, load } = useSettings()
  if (view) return children(view)
  return (
    <Message
      level="warning"
      label={t('checks.state.warning')}
      action={<Button onClick={() => void load().catch(report)}>{t('common.retry')}</Button>}
    >
      {t('settings.unavailable')}
    </Message>
  )

  function report(error: unknown) {
    if (!(error instanceof ApiError)) throw error
    showProblem(describeError(t, error))
  }
}

function Section({ tab, view }: { tab: TabId; view: SettingsView }) {
  const { t } = useTranslation()
  const Content = TABS[tab]
  const note = NOTES.find((id) => id === tab)
  return (
    <SettingsContext value={view}>
      {note && (
        <p className="flex items-center gap-2.5 rounded-lg bg-accent-soft px-4 py-2.5 text-accent-ink">
          <Info className="size-4 shrink-0" aria-hidden />
          {t(`settings.${note}.note`)}
        </p>
      )}
      <Content />
    </SettingsContext>
  )
}

function ResetSection({ section }: { section: SectionName }) {
  const { t } = useTranslation()
  const { view, reset } = useSettings()
  if (!view || JSON.stringify(view.values[section]) === JSON.stringify(view.defaults[section])) return null

  function confirm() {
    reset(section).catch((error: unknown) => {
      if (!(error instanceof ApiError)) throw error
      showProblem(describeError(t, error))
    })
  }

  return (
    <AlertDialog.Root>
      <AlertDialog.Trigger asChild>
        <Button icon={RotateCcw} variant="ghost">
          {t('settings.resetSection')}
        </Button>
      </AlertDialog.Trigger>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="fixed inset-0 z-40 animate-fade bg-canvas/70" />
        <AlertDialog.Content className="fixed top-1/2 left-1/2 z-50 w-96 -translate-1/2 animate-fade rounded-xl border border-line-strong bg-panel p-5">
          <AlertDialog.Title className="font-semibold">{t(`settings.${section}.title`)}</AlertDialog.Title>
          <AlertDialog.Description className="mt-1 text-muted">
            {t('settings.resetConfirm')}
          </AlertDialog.Description>
          <div className="mt-5 flex justify-end gap-2">
            <AlertDialog.Cancel asChild>
              <Button>{t('settings.resetNo')}</Button>
            </AlertDialog.Cancel>
            <AlertDialog.Action asChild>
              <Button variant="primary" onClick={confirm}>
                {t('settings.resetYes')}
              </Button>
            </AlertDialog.Action>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  )
}
