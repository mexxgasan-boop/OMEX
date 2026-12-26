import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { Panel } from '../../ui/panel'

interface RecentListProps {
  title: string
  aside?: ReactNode
  empty: string
  /** undefined — ещё загружаются. */
  rows: { id: number; name: string; details: string; to?: string }[] | undefined
}

export function RecentList({ title, aside, empty, rows }: RecentListProps) {
  return (
    <Panel title={title} aside={aside}>
      {rows?.length === 0 && <p className="border-t border-line px-5 py-6 text-muted">{empty}</p>}
      <ul>
        {rows?.map(({ id, name, details, to }) => (
          <li key={id} className="flex items-baseline justify-between gap-4 border-t border-line px-5 py-2.5">
            {to ? (
              <Link to={to} draggable={false} className="truncate hover:text-accent-ink">
                {name}
              </Link>
            ) : (
              <span className="truncate">{name}</span>
            )}
            <span className="shrink-0 text-xs text-muted">{details}</span>
          </li>
        ))}
      </ul>
    </Panel>
  )
}
