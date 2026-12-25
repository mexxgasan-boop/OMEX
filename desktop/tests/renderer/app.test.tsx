import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import i18n from 'i18next'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { BackendState } from '../../src/shared/bridge'
import type { Check, Dashboard } from '../../src/renderer/src/api/types'
import { App } from '../../src/renderer/src/app'
import { SECTIONS } from '../../src/renderer/src/features'
import { ErrorBoundary } from '../../src/renderer/src/shell/error-boundary'
import { useBackend } from '../../src/renderer/src/state/backend'
import { connect, fakeApi, fakeBridge, Refusal, resetStores } from './support'

const EMPTY: Dashboard = {
  projects: 0,
  clips_found: 0,
  clips_ready: 0,
  exports_completed: 0,
  analyzed_ms: 0,
  active_jobs: 0,
  recent_projects: [],
  recent_exports: [],
}
const check = (id: Check['id'], status: Check['status'], code: string, details: Check['details'] = {}) =>
  ({ id, status, code, details }) satisfies Check
const GOOD = [
  check('memory', 'ok', 'ok', { bytes: 16 * 1024 ** 3 }),
  check('nvenc', 'ok', 'ok'),
  check('storage', 'ok', 'ok', { free_bytes: 57 * 1024 ** 3 }),
]

let bridge: ReturnType<typeof fakeBridge>['bridge']

beforeEach(() => {
  resetStores()
  window.location.hash = '#/'
  bridge = fakeBridge().bridge
})
afterEach(() => i18n.changeLanguage('ru'))

async function open(answers: Parameters<typeof fakeApi>[0] = {}) {
  const api = fakeApi({
    'GET /api/dashboard': () => EMPTY,
    'GET /api/system/checks': () => GOOD,
    'GET /api/storage': () => ({}),
    ...answers,
  })
  await connect()
  render(<App />)
  return { api, user: userEvent.setup() }
}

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
    expect(start.getAllByRole('article')).toHaveLength(3)
    expect(start.getAllByText(/^В разработке · этап \d$/)).toHaveLength(3)
    expect(start.queryAllByRole('button')).toEqual([])
    expect(start.queryAllByRole('link')).toEqual([])
  })

  it('показывает сводку из базы', async () => {
    await open({
      'GET /api/dashboard': (): Dashboard => ({
        ...EMPTY,
        clips_found: 1234,
        analyzed_ms: 5_400_000,
        active_jobs: 2,
        recent_projects: [{ id: 1, name: 'Стрим в пятницу', updated_at: '2026-12-20T18:30:00Z', clips: 3 }],
      }),
    })
    const stats = within(screen.getByRole('region', { name: 'Статистика' }))
    await waitFor(() => expect(stats.getByText(/^1\s234$/)).toBeTruthy())
    expect(stats.getByText(/^1,5\sч$/)).toBeTruthy()
    expect(screen.getByText('Выполняются 2 задачи')).toBeTruthy()
    const project = screen.getByText('Стрим в пятницу').closest('li')
    expect(project?.textContent).toMatch(/3 клипа · 20 дек\. 2026/)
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
