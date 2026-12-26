import { act, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, expect, it } from 'vitest'
import type { Job } from '../../src/renderer/src/api/types'
import { receiveJob } from '../../src/renderer/src/state/projects'
import { openApp } from './open-app'
import { fakeBridge, job, project, Refusal, resetStores } from './support'

let bridge: ReturnType<typeof fakeBridge>['bridge']

beforeEach(() => {
  resetStores()
  bridge = fakeBridge().bridge
})

const main = () => within(screen.getByRole('main'))
const row = async (name: string) => {
  const item = (await main().findByText(name)).closest('li')
  if (!item) throw new Error(`«${name}» не в списке`)
  return within(item)
}
const heading = () => screen.getByRole('heading', { level: 1 }).textContent
const event = (change: Partial<Job>) => act(() => receiveJob(job(change)))

describe('загрузка', () => {
  it('пустая очередь так и называется, а запуск анализа отмечен как будущий', async () => {
    await openApp('/upload')
    expect(main().getByText('Записей пока нет.')).toBeTruthy()
    const queue = within(main().getByRole('region', { name: 'Очередь' }))
    expect(queue.getByText('В разработке · этап 3')).toBeTruthy()
    expect(queue.queryAllByRole('button')).toEqual([])
  })

  it('о негодном файле сказано почему, его можно прочитать ещё раз или убрать', async () => {
    let ready = false
    const { user } = await openApp('/upload', {
      'POST /api/projects': (body) =>
        ready && (body as { path: string }).path.endsWith('Стрим 1.mkv')
          ? { project: project(), created: true }
          : new Refusal('file_busy'),
    })
    bridge.pickRecordings.mockResolvedValue(['D:\\Записи\\Стрим 1.mkv', '/home/x/Стрим 2.mkv'])
    await user.click(main().getByRole('button', { name: 'Выбрать файлы' }))
    expect(bridge.pickRecordings).toHaveBeenCalledExactlyOnceWith({
      title: 'Выбрать файлы',
      multiple: true,
      filters: { video: 'Видео', all: 'Все файлы' },
    })
    for (const name of ['Стрим 1.mkv', 'Стрим 2.mkv']) {
      const alert = await (await row(name)).findByRole('alert')
      expect(alert.textContent).toBe('Файл ещё записывается. Остановите запись и повторите.')
    }

    ready = true
    await user.click((await row('Стрим 1.mkv')).getByRole('button', { name: 'Повторить' }))
    expect(await main().findByRole('link', { name: 'Стрим 1' })).toBeTruthy()
    await user.click((await row('Стрим 2.mkv')).getByRole('button', { name: 'Убрать из очереди' }))
    expect(main().queryByText('Стрим 2.mkv')).toBeNull()
  })

  it('в очереди видно, что это за файл', async () => {
    await openApp('/upload', { 'GET /api/projects': () => [project()] })
    const queued = await row('Стрим 1')
    expect(queued.getByText(/^·/).textContent.replace(/\s/g, ' ')).toBe(
      '· 5,7 ГБ · 1920×1080 · 60 FPS · H.264 · AAC',
    )
    expect(queued.getByText('2:00:00')).toBeTruthy()
    expect(queued.getByText('Повреждений нет')).toBeTruthy()
  })

  it('ход проверки виден по событиям, проверку можно остановить и продолжить', async () => {
    const { api, user } = await openApp('/upload', {
      'GET /api/projects': () => [project(1, { check: job() })],
      'POST /api/jobs/1/cancel': () => job({ status: 'cancelled', progress: 0.439 }),
      'POST /api/jobs/1/resume': () => job({ status: 'queued', progress: 0.439 }),
    })
    const queued = await row('Стрим 1')
    expect(queued.getByText('Ждёт проверки на повреждения')).toBeTruthy()

    event({ status: 'running', progress: 0.439 })
    // Не округляется вверх: «100 %» у незаконченной работы вводит в заблуждение.
    expect(queued.getByText(/^43\s%$/)).toBeTruthy()
    event({ status: 'running', progress: 0.439, eta_seconds: 130 })
    expect(queued.getByText(/^43\s% · осталось около 2\sмин$/)).toBeTruthy()

    await user.click(queued.getByRole('button', { name: 'Отмена' }))
    expect(await queued.findByText('Проверка на повреждения остановлена')).toBeTruthy()
    await user.click(queued.getByRole('button', { name: 'Продолжить' }))
    expect(await queued.findByText('Ждёт проверки на повреждения')).toBeTruthy()
    expect(api.sent('POST /api/jobs/1/resume')).toHaveLength(1)

    event({ status: 'completed', progress: 1 })
    expect(queued.getByText('Повреждений нет')).toBeTruthy()
  })

  it('итог проверки: повреждения и неудача с причиной', async () => {
    const { api, user } = await openApp('/upload', {
      'GET /api/projects': () => [
        project(1, { recording: { damage: [1, 2].map((s) => ({ start_ms: s, end_ms: s + 1 })) } }),
        project(2, {
          check: job({ id: 2, project_id: 2, status: 'failed', error_code: 'source_missing' }),
        }),
        project(3, { check: job({ id: 3, project_id: 3, status: 'failed', error_code: 'check_failed' }) }),
      ],
      'POST /api/jobs/3/resume': () => job({ id: 3, project_id: 3 }),
    })
    expect((await row('Стрим 1')).getByText('Найдены 2 повреждённых места')).toBeTruthy()
    expect((await row('Стрим 2')).getByText('Проверка прервалась: файл стал недоступен.')).toBeTruthy()
    const failed = await row('Стрим 3')
    expect(failed.getByText('Проверить запись не удалось. Подробности — в журнале.')).toBeTruthy()
    await user.click(failed.getByRole('button', { name: 'Повторить' }))
    await waitFor(() => expect(api.sent('POST /api/jobs/3/resume')).toHaveLength(1))
  })

  it('об оборванной записи и записи без звука предупреждает заранее', async () => {
    await openApp('/upload', {
      'GET /api/projects': () => [project(1, { recording: { interrupted: true, audio_tracks: [] } })],
    })
    const queued = await row('Стрим 1')
    expect(queued.getByText(/^Запись оборвана/)).toBeTruthy()
    expect(queued.getByText(/^В записи нет звука/)).toBeTruthy()
    expect(queued.getByText(/· без звука$/)).toBeTruthy()
  })
})

describe('пропавший файл', () => {
  const missing = (id: number) =>
    project(id, { check: job({ id, project_id: id }), recording: { missing: true } })

  it('можно указать новое место, соседние записи находятся сами', async () => {
    let lost = [missing(1), missing(2)]
    const { api, user } = await openApp('/upload', {
      'GET /api/projects': () => lost,
      'POST /api/projects/1/relocate': () => {
        lost = [project(1), project(2)]
        return { project: project(1), others: 1 }
      },
    })
    const first = await row('Стрим 1')
    expect(first.getByText('D:\\Записи\\Стрим 1.mkv')).toBeTruthy()
    expect(first.queryByText('Ждёт проверки на повреждения'), 'проверять нечего').toBeNull()

    const relocate = first.getByRole('button', { name: 'Указать новое место' })
    await user.click(relocate)
    expect(api.sent('POST /api/projects/1/relocate'), 'выбор отменён').toHaveLength(0)

    bridge.pickRecordings.mockResolvedValue(['E:\\Архив\\Стрим 1.mkv'])
    await user.click(relocate)
    expect(await screen.findByText('Рядом нашлась ещё 1 пропавшая запись')).toBeTruthy()
    expect(bridge.pickRecordings).toHaveBeenLastCalledWith(
      expect.objectContaining({ multiple: false, current: 'D:\\Записи\\Стрим 1.mkv' }),
    )
    expect(main().queryByRole('button', { name: 'Указать новое место' })).toBeNull()
  })

  it('чужая запись вместо своей не принимается', async () => {
    const { user } = await openApp('/history', {
      'GET /api/projects': () => [missing(1)],
      'POST /api/projects/1/relocate': () => new Refusal('source_mismatch'),
    })
    bridge.pickRecordings.mockResolvedValue(['E:\\другая.mkv'])
    await user.click((await row('Стрим 1')).getByRole('button', { name: 'Указать новое место' }))
    expect(await screen.findByText(/^Это другая запись/)).toBeTruthy()
    expect(main().getByRole('button', { name: 'Указать новое место' })).toBeTruthy()
  })
})

describe('проект', () => {
  it('открывается из истории и отмечается как недавний', async () => {
    const { api, user } = await openApp('/history', {
      'GET /api/projects': () => [project(2), project(1)],
      'POST /api/projects/1/open': () => project(1, { last_opened_at: '2026-12-26T10:00:00Z' }),
    })
    await user.click(await main().findByRole('link', { name: 'Стрим 1' }))
    expect(heading()).toBe('Стрим 1')
    await waitFor(() => expect(api.sent('POST /api/projects/1/open')).toHaveLength(1))
    await user.click(main().getByRole('link', { name: 'История проектов' }))
    await waitFor(() => expect(main().getAllByRole('listitem')[0]?.textContent).toContain('Стрим 1'))
    expect(api.sent('POST /api/projects/1/open')).toHaveLength(1)
  })

  it('показывает всё, что известно о файле', async () => {
    const tracks = [
      { codec: 'aac', channels: 2, title: 'Игра', language: null },
      { codec: 'pcm_s16le', channels: 1, title: null, language: 'rus' },
    ]
    await openApp('/history/1', {
      'GET /api/projects': () => [project(1, { recording: { fps: 59.94, audio_tracks: tracks } })],
    })
    const facts = within(main().getByRole('region', { name: 'Запись' }))
    const shown = facts.getAllByRole('definition').map(({ textContent }) => textContent.replace(/\s/g, ' '))
    expect(shown).toEqual([
      'Стрим 1.mkv',
      '5,7 ГБ',
      '2:00:00',
      '1920×1080',
      '59,94',
      'MKV',
      'H.264',
      '6 Мбит/с',
      'Игра, AAC, 2 каналаДорожка 2, PCM, 1 канал, rus',
    ])
  })

  it('переименовывается, а причина отказа видна в том же окне', async () => {
    let refuse = true
    const { api, user } = await openApp('/history/1', {
      'GET /api/projects': () => [project()],
      'PATCH /api/projects/1': (body) =>
        refuse ? new Refusal('internal_error', { details: { number: '1a' } }) : project(1, body as object),
    })
    await user.click(main().getByRole('button', { name: 'Переименовать проект' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Переименовать проект' }))
    const input = dialog.getByRole('textbox', { name: 'Название проекта' })
    expect(input).toHaveProperty('value', 'Стрим 1')
    await user.clear(input)
    await user.type(input, '  Финал турнира {Enter}')
    expect((await dialog.findByRole('alert')).textContent).toContain('Внутренняя ошибка № 1a.')

    refuse = false
    await user.click(dialog.getByRole('button', { name: 'Сохранить' }))
    await waitFor(() => expect(heading()).toBe('Финал турнира'))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(api.sent('PATCH /api/projects/1').at(-1)?.body).toEqual({ name: 'Финал турнира' })
  })

  it('удаляется только после подтверждения', async () => {
    const { api, user } = await openApp('/history/1', {
      'GET /api/projects': () => [project(1), project(2)],
      'DELETE /api/projects/1': () => undefined,
    })
    const remove = main().getByRole('button', { name: 'Удалить проект' })
    await user.click(remove)
    const question = within(screen.getByRole('alertdialog', { name: 'Удалить проект «Стрим 1»?' }))
    expect(question.getByText(/Файл записи останется на диске\./)).toBeTruthy()
    await user.click(question.getByRole('button', { name: 'Отмена' }))
    expect(api.sent('DELETE /api/projects/1')).toHaveLength(0)

    await user.click(remove)
    await user.click(screen.getByRole('button', { name: 'Удалить проект' }))
    await waitFor(() => expect(main().getAllByRole('listitem')).toHaveLength(1))
    expect(heading()).toBe('История проектов')
    expect(main().queryByText('Стрим 1')).toBeNull()
  })

  it('файл показывается в папке, а о неудаче сказано', async () => {
    const { user } = await openApp('/history', { 'GET /api/projects': () => [project()] })
    const show = (await row('Стрим 1')).getByRole('button', { name: 'Показать файл в папке' })
    await user.click(show)
    expect(bridge.showRecording).toHaveBeenCalledExactlyOnceWith(1)
    bridge.showRecording.mockResolvedValue(false)
    await user.click(show)
    expect(await screen.findByText(/^Не удалось показать файл\./)).toBeTruthy()
  })

  it('удалённый проект по старой ссылке не открывается', async () => {
    await openApp('/history/7')
    expect(main().getByText('Такого проекта нет. Возможно, он удалён.')).toBeTruthy()
    expect(main().getByRole('link', { name: 'История проектов' })).toBeTruthy()
  })

  it('список, который не загрузился, можно запросить снова', async () => {
    let broken = true
    const { user } = await openApp('/history', {
      'GET /api/projects': () => (broken ? new Refusal('other', { message: 'диск занят' }) : []),
    })
    expect(main().getByRole('alert').textContent).toContain('Действие не выполнено: диск занят')
    broken = false
    await user.click(main().getByRole('button', { name: 'Повторить' }))
    expect(await main().findByText(/^Проектов пока нет\./)).toBeTruthy()
    expect(main().queryByRole('alert')).toBeNull()
  })
})
