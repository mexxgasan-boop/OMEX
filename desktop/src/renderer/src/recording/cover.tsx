import { clsx } from 'clsx'
import { Film } from 'lucide-react'
import { useState } from 'react'
import { projectUrl } from '../api/client'
import type { Project } from '../api/types'
import { useFormat } from '../i18n/format'
import { useBackendPort } from '../state/backend'

/** Кадр из записи с её длительностью. */
export function Cover({ project, className }: { project: Project; className?: string }) {
  const format = useFormat()
  const port = useBackendPort()
  const url = port === null ? null : projectUrl(port, project.id, 'cover')
  const [brokenUrl, setBrokenUrl] = useState<string | null>(null)
  return (
    <span
      className={clsx(
        'relative flex aspect-video shrink-0 items-center justify-center overflow-hidden rounded-lg bg-canvas',
        className,
      )}
    >
      {url === null || url === brokenUrl ? (
        <Film className="size-5 text-faint" aria-hidden />
      ) : (
        <img
          src={url}
          alt=""
          draggable={false}
          onError={() => setBrokenUrl(url)}
          className={clsx('size-full object-contain', project.recording.missing && 'opacity-40')}
        />
      )}
      <span className="absolute right-1 bottom-1 rounded bg-canvas/85 px-1 text-2xs tabular-nums">
        {format.time(project.recording.duration_ms)}
      </span>
    </span>
  )
}
