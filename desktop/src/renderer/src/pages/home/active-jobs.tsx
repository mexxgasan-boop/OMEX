import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import type { Project } from '../../api/types'
import { CheckState } from '../../recording/check-state'
import { Panel } from '../../ui/panel'

/** Задачи, которые выполняются или ждут очереди. */
export function ActiveJobs({ projects }: { projects: Project[] }) {
  const { t } = useTranslation()
  if (projects.length === 0) return null
  return (
    <Panel title={t('home.activeJobs')} hint={t('home.jobs', { count: projects.length })}>
      <ul>
        {projects.map((project) => (
          <li key={project.id} className="border-t border-line px-5 py-2.5">
            <Link
              to={`/history/${project.id}`}
              draggable={false}
              className="mb-1 block truncate hover:text-accent-ink"
            >
              {project.name}
            </Link>
            <CheckState project={project} />
          </li>
        ))}
      </ul>
    </Panel>
  )
}
