import { RefreshCw } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { api } from '../api/client'
import type { Check } from '../api/types'
import { describeError } from '../i18n/errors'
import { useFormat, type Format } from '../i18n/format'
import { useLoaded } from '../state/use-loaded'
import { Button } from '../ui/button'
import { Panel } from '../ui/panel'
import { StateIcon } from '../ui/state-icon'

const loadChecks = () => api((client) => client.GET('/api/system/checks'))
const repeatChecks = () => api((client) => client.POST('/api/system/checks'))

/** Готовность компьютера к работе: главная страница и раздел «Диагностика». */
export function SystemChecks() {
  const { t } = useTranslation()
  const { data, error, loading, reload } = useLoaded(loadChecks)
  const errors = data?.filter(({ status }) => status === 'error').length ?? 0
  const warnings = data?.filter(({ status }) => status === 'warning').length ?? 0

  let summary: string | undefined
  if (loading) summary = t('checks.running')
  else if (errors) summary = t('checks.errors', { count: errors })
  else if (warnings) summary = t('checks.warnings', { count: warnings })
  else if (data) summary = t('checks.allGood')

  return (
    <Panel
      title={t('checks.title')}
      hint={summary}
      aside={
        <Button icon={RefreshCw} busy={loading} onClick={() => void reload(repeatChecks)}>
          {t('checks.again')}
        </Button>
      }
    >
      {error && (
        <p role="alert" className="border-t border-line px-5 py-3 text-critical">
          {describeError(t, error)}
        </p>
      )}
      <ul>
        {data?.map((check) => (
          <CheckRow key={check.id} check={check} />
        ))}
      </ul>
    </Panel>
  )
}

function CheckRow({ check }: { check: Check }) {
  const { t } = useTranslation()
  const format = useFormat()
  const { id, status, code } = check
  return (
    <li className="flex items-start gap-3 border-t border-line px-5 py-2.5" data-check={id}>
      <StateIcon level={status} label={t(`checks.state.${status}`)} className="mt-0.5" />
      <div className="min-w-0 flex-1">
        <p>{t(`checks.name.${id}`)}</p>
        <p className="text-xs break-words text-muted">
          {/* Набор подстановок зависит от проверки, ключ приходит от backend. */}
          {t(`checks.result.${id}.${code}` as never, formatDetails(check.details, format))}
        </p>
      </div>
      {id === 'storage' && status !== 'ok' && (
        <Link
          to="/settings/storage"
          draggable={false}
          className="shrink-0 text-xs text-accent-ink hover:underline"
        >
          {t('checks.openStorage')}
        </Link>
      )}
    </li>
  )
}

function formatDetails(details: Check['details'], format: Format) {
  return Object.fromEntries(
    Object.entries(details).map(([name, value]) => [
      name,
      typeof value === 'number' && name.endsWith('bytes') ? format.bytes(value) : (value ?? '—'),
    ]),
  )
}
