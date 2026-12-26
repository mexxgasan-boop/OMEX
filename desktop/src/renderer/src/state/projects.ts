import i18n from 'i18next'
import { create } from 'zustand'
import { api, ApiError } from '../api/client'
import type { Job, Project } from '../api/types'
import { describeError } from '../i18n/errors'
import { forgetPosition } from './positions'
import { showProblem } from './toasts'

interface ProjectsStore {
  /** Недавние первыми. null — список ещё не получен. */
  items: Project[] | null
  error: ApiError | null
  /** Последнее, что стало известно о каждой задаче, и когда именно. */
  jobs: ReadonlyMap<number, { job: Job; at: number }>
  /** Когда backend в последний раз сообщал, что сведения о проекте уточнились. */
  changed: ReadonlyMap<number, number>
}

/** Проекты вместе с ходом их задач. Обновляются событиями backend, поэтому список один на все страницы. */
export const useProjects = create<ProjectsStore>(() => ({
  items: null,
  error: null,
  jobs: new Map(),
  changed: new Map(),
}))

export const useProject = (id: number) => useProjects(({ items }) => items?.find((item) => item.id === id))

let loading: Promise<void> | null = null
/** Сколько раз список устаревал: проект добавили, изменили, удалили или часть событий могла пропасть. */
let changes = 0

/** Загружает список. Заодно backend проверяет, на месте ли файлы записей. */
export function loadProjects(): Promise<void> {
  loading ??= readList().finally(() => (loading = null))
  return loading
}

/** Загружает список заново, даже если он уже загружается: тот ответ может быть устаревшим. */
export function reloadProjects(): Promise<void> {
  changes++
  return loadProjects()
}

async function readList(): Promise<void> {
  let before: number, askedAt: number, items: Project[]
  try {
    do {
      before = changes
      askedAt = performance.now()
      items = await api((client) => client.GET('/api/projects'))
      // Пока спящий диск просыпался, список успели изменить: этот ответ уже устарел.
    } while (before !== changes)
    useProjects.setState({ items: arrange(items, askedAt), error: null })
  } catch (error) {
    if (!(error instanceof ApiError)) throw error
    useProjects.setState({ error })
  }
}

/** Добавляет файл записи. Уже знакомую запись backend узнаёт сам: тогда created — false. */
export async function addProject(path: string): Promise<{ project: Project; created: boolean }> {
  const askedAt = performance.now()
  const answer = await api((client) => client.POST('/api/projects', { body: { path } }))
  put(answer.project, askedAt)
  return answer
}

/** Backend сообщил, что сведения о записи уточнились: проект нужно перечитать. */
export function projectChanged(id: number): Promise<void> {
  useProjects.setState(({ changed }) => ({ changed: new Map(changed).set(id, performance.now()) }))
  return refreshProject(id)
}

async function refreshProject(id: number): Promise<void> {
  const askedAt = performance.now()
  try {
    put(await api((client) => client.GET('/api/projects/{project_id}', at(id))), askedAt)
  } catch (error) {
    if (!(error instanceof ApiError)) throw error
    // Проект мог быть удалён, пока шёл ответ.
    await loadProjects()
  }
}

/** Отмечает, что проект открыли: недавние стоят в списках первыми. */
export async function openProject(id: number): Promise<void> {
  const askedAt = performance.now()
  put(await api((client) => client.POST('/api/projects/{project_id}/open', at(id))), askedAt)
}

export async function renameProject(id: number, name: string): Promise<void> {
  const askedAt = performance.now()
  const body = { name }
  put(await api((client) => client.PATCH('/api/projects/{project_id}', { ...at(id), body })), askedAt)
}

/** Удаляет проект из MEXEDIT. Файл записи остаётся на диске. */
export async function deleteProject(id: number): Promise<void> {
  await api((client) => client.DELETE('/api/projects/{project_id}', at(id)))
  changes++
  forgetPosition(id)
  useProjects.setState(({ items }) => ({ items: items?.filter((item) => item.id !== id) ?? null }))
}

/** Указывает новое место записи. Возвращает, сколько ещё пропавших записей нашлось рядом с ней. */
export async function relocateProject(id: number, path: string): Promise<number> {
  const askedAt = performance.now()
  const { project, others } = await api((client) =>
    client.POST('/api/projects/{project_id}/relocate', { ...at(id), body: { path } }),
  )
  put(project, askedAt)
  if (others) await loadProjects()
  return others
}

export async function cancelJob(id: number): Promise<void> {
  const askedAt = performance.now()
  const params = { path: { job_id: id } }
  await attempt(async () =>
    receiveJob(await api((client) => client.POST('/api/jobs/{job_id}/cancel', { params })), askedAt),
  )
}

/** Продолжает остановленную задачу с того же места. */
export async function resumeJob(id: number): Promise<void> {
  const askedAt = performance.now()
  const params = { path: { job_id: id } }
  await attempt(async () =>
    receiveJob(await api((client) => client.POST('/api/jobs/{job_id}/resume', { params })), askedAt),
  )
}

/** Новое состояние задачи: из события или из ответа на запрос, отправленный в указанное время. */
export function receiveJob(received: Job, askedAt = performance.now()): void {
  const job = newest(received, askedAt)
  useProjects.setState(({ items, jobs }) => ({
    items: items?.map((item) => (item.id === job.project_id ? { ...item, check: job } : item)) ?? null,
    jobs: new Map(jobs).set(job.id, { job, at: performance.now() }),
  }))
}

function put(project: Project, askedAt: number): void {
  changes++
  const { items, changed } = useProjects.getState()
  if ((changed.get(project.id) ?? 0) > askedAt) {
    // Сведения уточнились, пока шёл этот ответ. Успели ли они в него попасть, неизвестно.
    void refreshProject(project.id)
    return
  }
  const others = (items ?? []).filter(({ id }) => id !== project.id)
  useProjects.setState({ items: arrange([project, ...others], askedAt) })
}

function arrange(items: Project[], askedAt: number): Project[] {
  return items
    .map((item) => ({ ...item, check: item.check && newest(item.check, askedAt) }))
    .sort((a, b) => lastUsed(b) - lastUsed(a) || b.id - a.id)
}

const lastUsed = ({ created_at, last_opened_at }: Project) => Date.parse(last_opened_at ?? created_at)

/** Ответ на запрос может оказаться старше события, которое пришло, пока его ждали. */
function newest(read: Job, askedAt: number): Job {
  const known = useProjects.getState().jobs.get(read.id)
  if (!known) return read
  // В базу ход задачи попадает реже, чем в события: прочитанное оттуда не должно двигать его назад.
  const behind = known.job.status === read.status && known.job.progress > read.progress
  return known.at > askedAt || behind ? known.job : read
}

/** О неудаче сообщает всплывающим сообщением: своего места для ошибки у действия нет. */
async function attempt(action: () => Promise<void>): Promise<void> {
  try {
    await action()
  } catch (error) {
    if (!(error instanceof ApiError)) throw error
    showProblem(describeError(i18n.t, error))
  }
}

const at = (id: number) => ({ params: { path: { project_id: id } } })
