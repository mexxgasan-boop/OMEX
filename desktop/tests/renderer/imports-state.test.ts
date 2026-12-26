import { beforeEach, expect, it } from 'vitest'
import type { Project } from '../../src/renderer/src/api/types'
import { addRecordings, dismissImport, useImports } from '../../src/renderer/src/state/imports'
import { useProjects } from '../../src/renderer/src/state/projects'
import { useToasts } from '../../src/renderer/src/state/toasts'
import { connect, fakeApi, project, Refusal, resetStores } from './support'

type Answer = { project: Project; created: boolean } | Refusal

const states = () => useImports.getState().items.map(({ path, state }) => `${path}: ${state}`)

beforeEach(resetStores)

/** Backend читает файл, пока тест не скажет, чем это кончилось. */
async function open() {
  const reading = new Map<string, (answer: Answer) => void>()
  const api = fakeApi({
    'POST /api/projects': (body) =>
      new Promise((resolve) => reading.set((body as { path: string }).path, resolve)),
  })
  await connect()
  const finish = async (path: string, answer: Answer) => {
    await expect.poll(() => [...reading.keys()]).toContain(path)
    reading.get(path)?.(answer)
    reading.delete(path)
  }
  return { api, finish }
}

it('файлы читаются по два и в том порядке, в каком их выбрали', async () => {
  const { api, finish } = await open()
  addRecordings(['1.mp4', '2.mp4', '3.mp4', '4.mp4'])
  expect(states()).toEqual(['1.mp4: reading', '2.mp4: reading', '3.mp4: waiting', '4.mp4: waiting'])

  await finish('2.mp4', { project: project(2), created: true })
  await expect.poll(states).toEqual(['1.mp4: reading', '3.mp4: reading', '4.mp4: waiting'])
  expect(useProjects.getState().items?.map(({ id }) => id)).toEqual([2])

  for (const [index, path] of ['1.mp4', '3.mp4', '4.mp4'].entries()) {
    await finish(path, { project: project(index + 3), created: true })
  }
  await expect.poll(states).toEqual([])
  expect(api.sent('POST /api/projects').map(({ body }) => body)).toEqual(
    ['1.mp4', '2.mp4', '3.mp4', '4.mp4'].map((path) => ({ path })),
  )
  expect(useToasts.getState().items).toEqual([])
})

it('негодный файл не мешает остальным, остаётся с причиной и читается заново по просьбе', async () => {
  const { finish } = await open()
  addRecordings(['текст.mp4', 'стрим.mkv'])
  await finish('текст.mp4', new Refusal('video_unreadable'))
  await finish('стрим.mkv', { project: project(), created: true })
  await expect.poll(states).toEqual(['текст.mp4: failed'])
  expect(useImports.getState().items[0]?.error?.code).toBe('video_unreadable')

  addRecordings(['текст.mp4'])
  expect(states()).toEqual(['текст.mp4: reading'])
  await finish('текст.mp4', new Refusal('video_unreadable'))
  await expect.poll(states).toEqual(['текст.mp4: failed'])
  dismissImport('текст.mp4')
  expect(states()).toEqual([])
})

it('файл, который уже читается, и пустой путь в очередь не попадают', async () => {
  const { api } = await open()
  addRecordings(['1.mp4', '1.mp4', ''])
  addRecordings(['1.mp4', '2.mp4'])
  expect(states()).toEqual(['1.mp4: reading', '2.mp4: reading'])
  await expect.poll(() => api.sent('POST /api/projects')).toHaveLength(2)
})

it('знакомая запись второй раз не появляется, об этом сказано', async () => {
  const { finish } = await open()
  addRecordings(['1.mp4'])
  await finish('1.mp4', { project: project(1), created: false })
  await expect
    .poll(() => useToasts.getState().items)
    .toMatchObject([{ level: 'ok', text: 'Эта запись уже добавлена: «Стрим 1»' }])
  expect(states()).toEqual([])
})
