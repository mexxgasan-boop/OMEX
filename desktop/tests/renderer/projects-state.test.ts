import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { Project } from '../../src/renderer/src/api/types'
import { readPosition, savePosition } from '../../src/renderer/src/state/positions'
import {
  addProject,
  cancelJob,
  deleteProject,
  loadProjects,
  projectChanged,
  receiveJob,
  useProjects,
} from '../../src/renderer/src/state/projects'
import { useToasts } from '../../src/renderer/src/state/toasts'
import { connect, fakeApi, job, project, Refusal, resetStores } from './support'

const names = () => useProjects.getState().items?.map(({ name }) => name)
const check = () => useProjects.getState().items?.[0]?.check
const running = (progress: number) => job({ status: 'running', progress })

beforeEach(resetStores)

/** Список, который backend отдаёт не сразу: так бывает, пока просыпается диск с записями. */
async function slowList(rest: Parameters<typeof fakeApi>[0] = {}) {
  const waiting: ((items: Project[]) => void)[] = []
  fakeApi({ 'GET /api/projects': () => new Promise((resolve) => waiting.push(resolve)), ...rest })
  const answer = async (...items: Project[]) => {
    await expect.poll(() => waiting).toHaveLength(1)
    waiting.pop()?.(items)
  }
  const connected = connect()
  await answer(project(1, { check: running(0.2) }))
  await connected
  return { loading: loadProjects(), answer }
}

describe('список проектов', () => {
  it('первым стоит проект, который открывали последним', async () => {
    fakeApi({
      'GET /api/projects': () => [
        project(1, { created_at: '2026-12-20T10:00:00Z', last_opened_at: '2026-12-25T10:00:00Z' }),
        project(2, { created_at: '2026-12-24T10:00:00Z' }),
        project(3, { created_at: '2026-12-24T10:00:00Z' }),
      ],
    })
    await connect()
    expect(names()).toEqual(['Стрим 1', 'Стрим 3', 'Стрим 2'])
  })

  it('одновременные просьбы загрузить его — один запрос', async () => {
    const api = fakeApi()
    await connect()
    await Promise.all([loadProjects(), loadProjects()])
    expect(api.sent('GET /api/projects')).toHaveLength(2)
  })

  it('неудача не стирает прежний список и забывается после успеха', async () => {
    let broken = false
    fakeApi({ 'GET /api/projects': () => (broken ? new Refusal('internal_error') : [project()]) })
    await connect()
    broken = true
    await loadProjects()
    expect(useProjects.getState()).toMatchObject({ items: [{ id: 1 }], error: { code: 'internal_error' } })
    broken = false
    await loadProjects()
    expect(useProjects.getState().error).toBeNull()
  })

  it('устаревший в пути ответ не теряет только что добавленную запись', async () => {
    const { loading, answer } = await slowList({
      'POST /api/projects': () => ({ project: project(2), created: true }),
    })
    await addProject('D:\\Записи\\Стрим 2.mkv')
    await answer(project(1))
    // О новой записи этот ответ не знал, поэтому список спрашивают ещё раз.
    await answer(project(1), project(2, { name: 'Стрим 2, часть 1' }))
    await loading
    expect(names()).toEqual(['Стрим 2, часть 1', 'Стрим 1'])
  })
})

describe('событие об уточнённых сведениях', () => {
  it('короткая запись проверена раньше, чем пришёл ответ о её добавлении: итог проверки не теряется', async () => {
    let added: (answer: unknown) => void = () => undefined
    fakeApi({
      'POST /api/projects': () => new Promise((resolve) => (added = resolve)),
      'GET /api/projects/1': () => project(1, { recording: { damage: [{ start_ms: 0, end_ms: 1000 }] } }),
    })
    await connect()
    const adding = addProject('D:\\Записи\\Стрим 1.mkv')
    await projectChanged(1)
    receiveJob(job({ status: 'completed', progress: 1 }))
    added({ project: project(1, { check: running(0) }), created: true })
    await adding
    await vi.waitFor(() =>
      expect(useProjects.getState().items).toMatchObject([
        { check: { status: 'completed' }, recording: { damage: [{ end_ms: 1000 }] } },
      ]),
    )
  })
})

describe('ход задачи', () => {
  it('событие новее ответа, который его обогнало', async () => {
    const { loading, answer } = await slowList()
    receiveJob(job({ status: 'completed', progress: 1 }))
    await answer(project(1, { check: running(0.3) }))
    await loading
    expect(check()).toMatchObject({ status: 'completed', progress: 1 })
  })

  it('прочитанное из базы не двигает его назад', async () => {
    let stored = running(0.1)
    fakeApi({ 'GET /api/projects': () => [project(1, { check: stored })] })
    await connect()
    receiveJob(running(0.6))
    stored = running(0.4)
    await loadProjects()
    expect(check()?.progress).toBe(0.6)

    // Другое состояние — уже не запоздавшая запись, а новость.
    stored = job({ status: 'cancelled', progress: 0.4 })
    await loadProjects()
    expect(check()).toMatchObject({ status: 'cancelled', progress: 0.4 })
  })

  it('о неудавшейся отмене говорит всплывающее сообщение', async () => {
    fakeApi({
      'GET /api/projects': () => [project(1, { check: running(0.5) })],
      'POST /api/jobs/1/cancel': () => new Refusal('job_not_found'),
    })
    await connect()
    await cancelJob(1)
    expect(useToasts.getState().items).toMatchObject([{ level: 'error', text: 'Такой задачи уже нет.' }])
    expect(check()?.status).toBe('running')
  })
})

describe('удалённый проект', () => {
  it('исчезает вместе с запомненным местом просмотра', async () => {
    fakeApi({
      'GET /api/projects': () => [project(1), project(2)],
      'DELETE /api/projects/1': () => undefined,
    })
    await connect()
    savePosition(1, 5000)
    await deleteProject(1)
    expect(names()).toEqual(['Стрим 2'])
    expect(readPosition(1)).toBe(0)
  })

  it('пропадает из списка, если удалён в то время, как о нём спрашивали', async () => {
    let items = [project(1), project(2)]
    fakeApi({
      'GET /api/projects': () => items,
      'GET /api/projects/1': () => new Refusal('project_not_found'),
    })
    await connect()
    items = [project(2)]
    await projectChanged(1)
    expect(names()).toEqual(['Стрим 2'])
  })
})
