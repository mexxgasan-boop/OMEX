import { clsx } from 'clsx'
import { useTranslation } from 'react-i18next'
import { NavLink } from 'react-router'
import { SECTIONS } from '../features'
import { Logo } from '../ui/logo'
import { StatusPanel } from './status-panel'

export function Sidebar() {
  const { t } = useTranslation()
  return (
    <aside className="flex w-60 shrink-0 flex-col border-r border-line bg-panel">
      <div className="flex h-12 shrink-0 items-center gap-2.5 px-4 window-drag">
        <Logo className="size-6" />
        <span className="font-semibold tracking-wide">MEXEDIT</span>
      </div>
      <nav aria-label={t('nav.label')} className="min-h-0 flex-1 overflow-y-auto px-2 py-2">
        <ul className="flex flex-col gap-0.5">
          {SECTIONS.map(({ id, path, icon: Icon, plannedFor }) => (
            <li key={id}>
              <NavLink
                to={path}
                draggable={false}
                className={({ isActive }) =>
                  clsx(
                    'group flex h-9 items-center gap-3 rounded-lg px-2.5 transition-colors',
                    isActive
                      ? 'bg-raised font-medium text-ink'
                      : 'text-muted hover:bg-raised/60 hover:text-ink',
                  )
                }
              >
                <Icon className="size-4 shrink-0 group-aria-[current=page]:text-accent-ink" aria-hidden />
                <span className="min-w-0 flex-1 truncate">{t(`nav.${id}`)}</span>
                {plannedFor && (
                  <span className="text-2xs font-normal text-faint">
                    {t('stage.short', { stage: plannedFor })}
                  </span>
                )}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <StatusPanel />
    </aside>
  )
}
