import i18n from 'i18next'
import { create } from 'zustand'
import { ApiError } from '../api/client'
import { addProject } from './projects'
import { showNotice } from './toasts'

export interface Import {
  path: string
  state: 'waiting' | 'reading' | 'failed'
  error: ApiError | null
}

/** Файлы, которые добавляются прямо сейчас, и те, что добавить не удалось. */
export const useImports = create<{ items: Import[] }>(() => ({ items: [] }))

/** Больше двух сразу жёсткому диску только мешает. */
const AT_ONCE = 2

/** Добавляет записи в MEXEDIT. Сами файлы остаются на месте. */
export function addRecordings(paths: string[]): void {
  const { items } = useImports.getState()
  const active = new Set(items.filter(({ state }) => state !== 'failed').map(({ path }) => path))
  const added = [...new Set(paths)].filter((path) => path && !active.has(path))
  useImports.setState({
    items: [
      ...items.filter(({ path }) => !added.includes(path)),
      ...added.map((path): Import => ({ path, state: 'waiting', error: null })),
    ],
  })
  readNext()
}

export function dismissImport(path: string): void {
  useImports.setState(({ items }) => ({ items: items.filter((item) => item.path !== path) }))
}

function readNext(): void {
  const { items } = useImports.getState()
  const free = AT_ONCE - items.filter(({ state }) => state === 'reading').length
  for (const { path } of items.filter(({ state }) => state === 'waiting').slice(0, free)) {
    update(path, 'reading')
    void read(path).finally(readNext)
  }
}

async function read(path: string): Promise<void> {
  try {
    const { project, created } = await addProject(path)
    dismissImport(path)
    if (!created) showNotice(i18n.t('upload.already', { name: project.name }))
  } catch (error) {
    if (!(error instanceof ApiError)) throw error
    update(path, 'failed', error)
  }
}

function update(path: string, state: Import['state'], error: ApiError | null = null): void {
  useImports.setState(({ items }) => ({
    items: items.map((item) => (item.path === path ? { path, state, error } : item)),
  }))
}
