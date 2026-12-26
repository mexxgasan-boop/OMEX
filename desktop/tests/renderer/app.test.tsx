import { act, render, screen, waitFor, within } from '@testing-library/react'
import i18n from 'i18next'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { BackendState } from '../../src/shared/bridge'
import type { Dashboard } from '../../src/renderer/src/api/types'
import { SECTIONS } from '../../src/renderer/src/features'
import { ErrorBoundary } from '../../src/renderer/src/shell/error-boundary'
import { useBackend } from '../../src/renderer/src/state/backend'
import { check, EMPTY, openApp } from './open-app'
import { fakeBridge, job, project, Refusal, resetStores } from './support'

let bridge: ReturnType<typeof fakeBridge>['bridge']

beforeEach(() => {
  resetStores()
  bridge = fakeBridge().bridge
})
afterEach(() => i18n.changeLanguage('ru'))

const open = (answers: Parameters<typeof openApp>[1] = {}) => openApp('/', answers)
const setState = (state: BackendState) => act(() => useBackend.setState({ state }))
const navigation = () => within(screen.getByRole('navigation', { name: 'Разделы приложения' }))
const main = () => within(screen.getByRole('main'))

describe('навигация', () => {
  it('ведёт в каждый раздел; у недоделанных указан этап и нет ни одной кнопки', async () => {
    const { user } = await open()
    const links = navigation().getAllByRole('link')
    expect(links).toHaveLength(SECTIONS.length)
    for (const [index, { id, plannedFor }] of SECTIONS.entries()) {
      const link = links[index]
      if (!link) throw new Error(`Нет ссылки ${id}`)
      await user.click(link)
      expect(link.getAttribute('aria-current')).toBe('page')
      expect(main().getByRole('heading', { level: 1 }).textContent).toBe(i18n.t(`nav.${id}`))
      if (!plannedFor) continue
      expect(link.textContent).toContain(`этап ${plannedFor}`)
      expect(main().getByText(`В разработке · этап ${plannedFor}`)).toBeTruthy()
      expect(main().queryAllByRole('button')).toEqual([])
      expect(main().queryAllByRole('link')).toEqual([])
    }
  })

  it('язык меняется во всём приложении и запоминается для следующего запуска', async () => {
    const { user } = await open()
    await user.click(navigation().getByRole('link', { name: 'Настройки' }))
    await user.click(await screen.findByRole('link', { name: 'Интерфейс' }))
    await user.click(screen.getByRole('radio', { name: 'English' }))
    expect(await screen.findByRole('link', { name: 'Settings' })).toBeTruthy()
    expect(document.documentElement.lang).toBe('en')
    expect(localStorage.getItem('language')).toBe('en')
  })
})

describe('главная', () => {
  it('будущие действия не выглядят кнопками', async () => {
    await open()
    const start = within(screen.getByRole('region', { name: 'Начать работу' }))
    expect(start.getAllByRole('button')).toEqual([start.getByRole('button', { name: /^Загрузить запись/ })])
    expect(start.queryAllByRole('link')).toEqual([])
    const planned = start.getAllByRole('article')
    expect(planned).toHaveLength(2)
    for (const card of planned) expect(card.textContent).toMatch(/В разработке · этап \d/)
  })

  it('кнопка «Загрузить запись» открывает выбор файлов и ведёт к очереди', async () => {
    const { user } = await open({ 'POST /api/projects': () => ({ project: project(), created: true }) })
    const upload = screen.getByRole('button', { name: /^Загрузить запись/ })
    await user.click(upload)
    expect(main().getByRole('heading', { level: 1 }).textContent, 'выбор отменён').toBe('Главная')

    bridge.pickRecordings.mockResolvedValue(['D:\\Записи\\Стрим 1.mkv'])
    await user.click(upload)
    await waitFor(() => expect(main().getByRole('heading', { level: 1 }).textContent).toBe('Загрузить стрим'))
    expect(await main().findByRole('link', { name: 'Стрим 1' })).toBeTruthy()
  })

  it('показывает сводку из базы, последние проекты и активные задачи', async () => {
    const { user } = await open({
      'GET /api/dashboard': (): Dashboard => ({ ...EMPTY, clips_found: 1234, analyzed_ms: 5_400_000 }),
      'GET /api/projects': () => [
        project(1, { clips: 3 }),
        project(2, { check: job({ id: 2, project_id: 2, status: 'running', progress: 0.4 }) }),
        // Пропавший файл проверить нельзя: его задача ждёт, пока он найдётся.
        project(3, { check: job({ id: 3, project_id: 3 }), recording: { missing: true } }),
      ],
    })
    const stats = within(screen.getByRole('region', { name: 'Статистика' }))
    await waitFor(() => expect(stats.getByText(/^1\s234$/)).toBeTruthy())
    expect(stats.getByText(/^1,5\sч$/)).toBeTruthy()

    const active = within(screen.getByRole('region', { name: 'Активные задачи' }))
    expect(active.getByText('В работе и в очереди: 1')).toBeTruthy()
    expect(active.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('40')

    const recent = within(screen.getByRole('region', { name: 'Последние проекты' }))
    expect(recent.getAllByRole('listitem')).toHaveLength(3)
    expect(recent.getByText('Стрим 1').closest('li')?.textContent).toMatch(/3 клипа · 20 дек\. 2026/)
    await user.click(recent.getByRole('link', { name: 'Стрим 1' }))
    expect(main().getByRole('heading', { level: 1 }).textContent).toBe('Стрим 1')
  })

  it('до ответа backend показывает прочерки, а не нули', async () => {
    await open({ 'GET /api/dashboard': () => new Promise(() => undefined) })
    const stats = within(screen.getByRole('region', { name: 'Статистика' }))
    expect(stats.getAllByText('—')).toHaveLength(4)
  })

  it('ошибку загрузки можно повторить', async () => {
    let broken = true
    const { user } = await open({
      'GET /api/dashboard': () =>
        broken ? new Refusal('internal_error', { details: { number: 'ab12cd34' } }) : EMPTY,
    })
    expect((await screen.findByRole('alert')).textContent).toContain('Внутренняя ошибка № ab12cd34.')
    broken = false
    await user.click(screen.getByRole('button', { name: 'Повторить' }))
    expect(await screen.findByText(/^Проектов пока нет/)).toBeTruthy()
  })
})

describe('проверка компьютера', () => {
  it('подставляет подробности и подводит итог', async () => {
    await open()
    expect(await screen.findByText('Всё готово к работе')).toBeTruthy()
    expect(screen.getByText(/^16\sГБ$/)).toBeTruthy()
    expect(screen.getByText(/^Доступны, свободно 57\sГБ$/)).toBeTruthy()
  })

  it('повторная проверка выполняется заново, а о проблеме с папкой есть ссылка в настройки', async () => {
    const { api, user } = await open({
      'POST /api/system/checks': () => [
        check('nvenc', 'warning', 'unavailable'),
        check('storage', 'error', 'drive_missing', { path: 'E:\\Клипы' }),
      ],
    })
    await user.click(await screen.findByRole('button', { name: 'Проверить снова' }))
    expect(await screen.findByText('Диск не подключён: E:\\Клипы')).toBeTruthy()
    expect(screen.getByText('1 проблема требует внимания')).toBeTruthy()
    expect(api.sent('POST /api/system/checks')).toHaveLength(1)

    await user.click(screen.getByRole('link', { name: 'Настроить папки' }))
    expect(await screen.findByRole('heading', { name: 'Папки' })).toBeTruthy()
  })
})

describe('состояние backend', () => {
  const status = () => screen.getByTestId('backend-status').textContent

  it('панель отличает работу, обрыв связи и сбой', async () => {
    await open()
    expect(status()).toContain('работает')
    expect(screen.getByRole('meter', { name: 'CPU' }).getAttribute('aria-valuetext')).toMatch(/^12\s%$/)
    expect(screen.getByRole('meter', { name: 'GPU' }).getAttribute('aria-valuetext')).toBe('—')
    act(() => useBackend.setState({ online: false }))
    expect(status()).toContain('нет связи')
    setState({ phase: 'restarting', attempt: 2 })
    expect(status()).toContain('перезапускается')
    expect(main().getByText(/перезапускается после сбоя, попытка 2/)).toBeTruthy()
  })

  it('объясняет, почему модуль не запустился, и даёт запустить снова', async () => {
    const { user } = await open()
    setState({
      phase: 'failed',
      failure: {
        code: 'database_corrupted',
        message: '',
        details: { path: 'C:\\mexedit.db', output: 'строка журнала' },
      },
    })
    const alert = within(main().getByRole('alert'))
    expect(alert.getByText(/^База данных повреждена: C:\\mexedit\.db/)).toBeTruthy()
    expect(alert.getByText('строка журнала')).toBeTruthy()
    await user.click(alert.getByRole('button', { name: 'Открыть папку данных' }))
    expect(bridge.openFolder).toHaveBeenCalledWith('data')
    await user.click(alert.getByRole('button', { name: 'Запустить снова' }))
    expect(bridge.backend.restart).toHaveBeenCalledOnce()
  })

  it('после перезапуска данные загружаются заново', async () => {
    const { api } = await open()
    await screen.findByText('Всё готово к работе')
    setState({ phase: 'restarting', attempt: 1 })
    setState({ phase: 'ready', port: 4322, version: '0.1.0' })
    await waitFor(() => expect(api.sent('GET /api/dashboard')).toHaveLength(2))
  })

  it('неудачное открытие папки видно пользователю', async () => {
    const { user } = await open({ 'GET /api/system': () => new Promise(() => undefined) })
    bridge.openFolder.mockResolvedValue(false)
    await user.click(navigation().getByRole('link', { name: 'Настройки' }))
    await user.click(await screen.findByRole('link', { name: 'Диагностика' }))
    await user.click(await screen.findByRole('button', { name: 'Открыть папку логов' }))
    expect(await screen.findByText(/^Не удалось открыть папку\./)).toBeTruthy()
  })
})

describe('сбой интерфейса', () => {
  it('вместо пустого окна — объяснение, а причина в журнале', () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined)
    const Broken = () => {
      throw new Error('поломка')
    }
    render(
      <ErrorBoundary>
        <Broken />
      </ErrorBoundary>,
    )
    expect(screen.getByRole('button', { name: 'Перезагрузить интерфейс' })).toBeTruthy()
    expect(bridge.log).toHaveBeenCalledExactlyOnceWith('error', expect.stringContaining('поломка'))
  })
})
