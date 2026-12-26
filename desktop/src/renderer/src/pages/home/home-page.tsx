import { MessagesSquare, Radio, Upload } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'
import { api } from '../../api/client'
import type { Project } from '../../api/types'
import { describeError } from '../../i18n/errors'
import { useFormat } from '../../i18n/format'
import { BackendGate } from '../../shell/backend-gate'
import { Page } from '../../shell/page'
import { addRecordings } from '../../state/imports'
import { useProjects } from '../../state/projects'
import { pickRecordings } from '../../state/recordings'
import { useLoaded } from '../../state/use-loaded'
import { Button } from '../../ui/button'
import { Message } from '../../ui/message'
import { ProjectsProblem } from '../projects-problem'
import { SystemChecks } from '../system-checks'
import { ActiveJobs } from './active-jobs'
import { RecentList } from './recent-list'
import { StartButton, StartCard } from './start-card'
import { StatTile } from './stat-tile'

const RECENT = 5

const loadDashboard = () => api((client) => client.GET('/api/dashboard'))

const isActive = ({ check, recording }: Project) =>
  !recording.missing && (check?.status === 'queued' || check?.status === 'running')

export function HomePage() {
  const { t } = useTranslation()
  const navigate = useNavigate()

  async function upload() {
    const chosen = await pickRecordings({ title: t('upload.choose'), multiple: true })
    if (chosen.length === 0) return
    addRecordings(chosen)
    await navigate('/upload')
  }

  return (
    <Page title={t('nav.home')}>
      <div className="flex max-w-7xl flex-col gap-6">
        <section
          aria-label={t('home.start')}
          className="grid grid-cols-3 gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)]"
        >
          <StartButton
            icon={Upload}
            title={t('home.upload.title')}
            text={t('home.upload.text')}
            onClick={() => void upload()}
          />
          <StartCard
            icon={MessagesSquare}
            title={t('home.twitch.title')}
            text={t('home.twitch.text')}
            stage={7}
          />
          <StartCard icon={Radio} title={t('home.live.title')} text={t('home.live.text')} stage={8} />
        </section>
        <BackendGate>
          <Overview />
        </BackendGate>
      </div>
    </Page>
  )
}

function Overview() {
  const { t } = useTranslation()
  const format = useFormat()
  const { data, error, reload } = useLoaded(loadDashboard)
  const projects = useProjects(({ items }) => items)
  if (error && !data) {
    return (
      <Message
        level="error"
        label={t('checks.state.error')}
        action={<Button onClick={() => void reload()}>{t('common.retry')}</Button>}
      >
        {describeError(t, error)}
      </Message>
    )
  }
  const count = (value: number | undefined) => (value === undefined ? null : format.number(value))
  const active = projects?.filter(isActive)

  return (
    <>
      <section aria-label={t('home.stats')} className="grid grid-cols-4 gap-4">
        <StatTile label={t('home.clipsFound')} value={count(data?.clips_found)} />
        <StatTile label={t('home.clipsReady')} value={count(data?.clips_ready)} />
        <StatTile label={t('home.analyzed')} value={data ? format.duration(data.analyzed_ms) : null} />
        <StatTile label={t('home.exported')} value={count(data?.exports_completed)} />
      </section>
      <ProjectsProblem />
      <div className="grid grid-cols-2 items-start gap-4">
        <div className="flex flex-col gap-4">
          <ActiveJobs projects={active ?? []} />
          <RecentList
            title={t('home.recentProjects')}
            aside={active?.length === 0 && <span className="text-xs text-muted">{t('home.idle')}</span>}
            empty={t('home.noProjects')}
            rows={projects?.slice(0, RECENT).map(({ id, name, last_opened_at, created_at, clips }) => ({
              id,
              name,
              to: `/history/${id}`,
              details: [
                clips > 0 && t('home.clips', { count: clips }),
                format.date(last_opened_at ?? created_at),
              ]
                .filter(Boolean)
                .join(' · '),
            }))}
          />
          <RecentList
            title={t('home.recentExports')}
            empty={t('home.noExports')}
            rows={data?.recent_exports.map(({ id, title, finished_at }) => ({
              id,
              name: title,
              details: format.date(finished_at),
            }))}
          />
        </div>
        <SystemChecks />
      </div>
    </>
  )
}
