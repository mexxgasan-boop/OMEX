import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, it } from 'vitest'
import { openApp } from './open-app'
import { fakeBridge, project, resetStores } from './support'

let bridge: ReturnType<typeof fakeBridge>['bridge']

beforeEach(() => {
  resetStores()
  bridge = fakeBridge().bridge
})

const HINT = 'Отпустите, чтобы добавить записи'
const files = (...names: string[]) => ({
  dataTransfer: { types: ['Files'], files: names.map((name) => new File([], name)), dropEffect: 'none' },
})

it('файлы принимает любая страница: подсказывает, пока их несут, и ведёт к очереди', async () => {
  const { api } = await openApp('/settings', {
    'POST /api/projects': (body) => {
      const id = Number(/(\d)\.mkv$/.exec((body as { path: string }).path)?.[1])
      return { project: project(id), created: true }
    },
  })
  const over = files()
  // false — страница отменила обычное поведение браузера: он открыл бы файл вместо приложения.
  expect(fireEvent.dragOver(document.body, over)).toBe(false)
  expect(over.dataTransfer.dropEffect).toBe('copy')
  expect(screen.getByText(HINT)).toBeTruthy()
  fireEvent.dragLeave(document.body, { relatedTarget: null })
  expect(screen.queryByText(HINT)).toBeNull()

  // Если под курсором сменилась страница, о файлах над окном сначала говорит только dragenter.
  const entered = files()
  expect(fireEvent.dragEnter(document.body, entered)).toBe(false)
  expect(entered.dataTransfer.dropEffect).toBe('copy')
  expect(screen.getByText(HINT)).toBeTruthy()
  expect(fireEvent.drop(document.body, files('Стрим 1.mkv', 'Стрим 2.mkv'))).toBe(false)
  expect(screen.queryByText(HINT)).toBeNull()
  const queue = within(await screen.findByRole('region', { name: 'Очередь' }))
  await waitFor(() => expect(queue.getAllByRole('listitem')).toHaveLength(2))
  expect(api.sent('POST /api/projects').map(({ body }) => body)).toEqual([
    { path: 'D:\\Записи\\Стрим 1.mkv' },
    { path: 'D:\\Записи\\Стрим 2.mkv' },
  ])
})

it('файл без места на диске не пропадает молча', async () => {
  const { api } = await openApp('/')
  bridge.pathOf.mockReturnValue('')
  fireEvent.drop(document.body, files('видео из письма.mp4'))
  expect(await screen.findByText(/^Этого файла нет на диске\./)).toBeTruthy()
  expect(api.sent('POST /api/projects')).toEqual([])
})

it('текст и ссылки не принимает', async () => {
  await openApp('/')
  const text = { dataTransfer: { types: ['text/plain'], files: [], dropEffect: 'copy' } }
  expect(fireEvent.dragOver(document.body, text)).toBe(false)
  expect(text.dataTransfer.dropEffect).toBe('none')
  expect(screen.queryByText(HINT)).toBeNull()
  fireEvent.drop(document.body, text)
  expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Главная')
})
