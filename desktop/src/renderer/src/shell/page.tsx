import type { ReactNode } from 'react'

interface PageProps {
  title: string
  aside?: ReactNode
  children: ReactNode
}

/** Каркас страницы. За шапку перетаскивается окно; справа оставлено место системным кнопкам. */
export function Page({ title, aside, children }: PageProps) {
  return (
    <div className="flex h-full flex-col">
      <header
        className="flex h-12 shrink-0 items-center gap-4 border-b border-line pl-8 window-drag"
        style={{
          paddingRight: 'calc(100vw - env(titlebar-area-x, 0px) - env(titlebar-area-width, 100vw) + 1rem)',
        }}
      >
        <h1 className="flex-1 truncate text-sm font-semibold">{title}</h1>
        {aside && <div className="flex items-center gap-3 window-no-drag">{aside}</div>}
      </header>
      <div className="min-h-0 flex-1 scroll-area p-8">{children}</div>
    </div>
  )
}
