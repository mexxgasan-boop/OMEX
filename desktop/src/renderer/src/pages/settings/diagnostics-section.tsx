import { FolderOpen, RotateCw } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { api } from '../../api/client'
import type { SystemInfo } from '../../api/types'
import { useFormat } from '../../i18n/format'
import { openFolder } from '../../state/folders'
import { useLoaded } from '../../state/use-loaded'
import { Button } from '../../ui/button'
import { Panel } from '../../ui/panel'
import { SystemChecks } from '../system-checks'
import { Field } from './field'

const loadSystem = () => api((client) => client.GET('/api/system'))

export function DiagnosticsSection() {
  const { t } = useTranslation()
  const { data } = useLoaded(loadSystem)
  return (
    <>
      <SystemChecks />
      {data && <Computer info={data} />}
      <Panel title={t('settings.diagnostics.application')}>
        <Field label={t('settings.diagnostics.version')}>
          {() => <span className="text-muted select-text">{__APP_VERSION__}</span>}
        </Field>
        <Field label={t('settings.diagnostics.logs')} hint={t('settings.diagnostics.logsHint')}>
          {() => (
            <Button icon={FolderOpen} onClick={() => void openFolder('logs')}>
              {t('settings.diagnostics.openLogs')}
            </Button>
          )}
        </Field>
        <Field label={t('settings.diagnostics.data')} hint={t('settings.diagnostics.dataHint')}>
          {() => (
            <Button icon={FolderOpen} onClick={() => void openFolder('data')}>
              {t('settings.diagnostics.openData')}
            </Button>
          )}
        </Field>
        <Field label={t('settings.diagnostics.backend')} hint={t('settings.diagnostics.backendHint')}>
          {() => (
            <Button icon={RotateCw} onClick={() => void window.mexedit.backend.restart()}>
              {t('settings.diagnostics.restart')}
            </Button>
          )}
        </Field>
        <Field label={t('settings.diagnostics.licenses')} hint={t('settings.diagnostics.licensesHint')}>
          {() => (
            <Button icon={FolderOpen} onClick={() => void openFolder('licenses')}>
              {t('settings.diagnostics.openLicenses')}
            </Button>
          )}
        </Field>
      </Panel>
    </>
  )
}

function Computer({ info }: { info: SystemInfo }) {
  const { t } = useTranslation()
  const format = useFormat()
  const cores = t('settings.diagnostics.cores', { count: info.cpu_cores })
  const threads = t('settings.diagnostics.threads', { count: info.cpu_threads })
  const rows = [
    [t('settings.diagnostics.system'), [info.os_name, info.os_build].filter(Boolean).join(', ')],
    [t('settings.diagnostics.processor'), `${info.cpu_name}, ${cores}, ${threads}`],
    [t('settings.diagnostics.memory'), format.bytes(info.memory_bytes)],
    ...(info.gpus.length
      ? info.gpus.map((gpu) => [
          t('settings.diagnostics.graphics'),
          [
            gpu.name,
            gpu.memory_bytes && format.bytes(gpu.memory_bytes),
            gpu.driver_version && t('settings.diagnostics.driver', { version: gpu.driver_version }),
          ]
            .filter(Boolean)
            .join(', '),
        ])
      : [[t('settings.diagnostics.graphics'), t('settings.diagnostics.noGpu')]]),
  ]
  return (
    <Panel title={t('settings.diagnostics.computer')}>
      <dl className="select-text">
        {rows.map(([name, value], index) => (
          <div key={index} className="flex gap-4 border-t border-line px-5 py-2.5">
            <dt className="w-40 shrink-0 text-muted">{name}</dt>
            <dd className="min-w-0 break-words">{value}</dd>
          </div>
        ))}
      </dl>
    </Panel>
  )
}
