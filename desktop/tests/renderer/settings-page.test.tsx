import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it } from 'vitest'
import { STORAGE_KEYS } from '../../src/shared/bridge'
import type { FolderState } from '../../src/renderer/src/api/types'
import { SettingsPage } from '../../src/renderer/src/pages/settings/settings-page'
import { useSettings } from '../../src/renderer/src/state/settings'
import { connect, DEFAULTS, fakeApi, fakeBridge, Refusal, resetStores } from './support'

const GIB = 1024 ** 3

const folders = (change: Partial<Record<(typeof STORAGE_KEYS)[number], Partial<FolderState>>> = {}) =>
  Object.fromEntries(
    STORAGE_KEYS.map((key) => [
      key,
      {
        path: DEFAULTS.storage[key],
        status: 'ready',
        free_bytes: 57 * GIB,
        total_bytes: 100 * GIB,
        ...change[key],
      },
    ]),
  )

let bridge: ReturnType<typeof fakeBridge>['bridge']

beforeEach(() => {
  resetStores()
  bridge = fakeBridge().bridge
})

async function open(tab: string, answers: Parameters<typeof fakeApi>[0] = {}) {
  const api = fakeApi({ 'GET /api/storage': () => folders(), ...answers })
  await connect()
  render(
    <MemoryRouter initialEntries={[`/settings/${tab}`]}>
      <Routes>
        <Route path="/settings/:tab?" element={<SettingsPage />} />
      </Routes>
    </MemoryRouter>,
  )
  return { api, user: userEvent.setup() }
}

const patches = (api: ReturnType<typeof fakeApi>) => api.sent('PATCH /api/settings').map(({ body }) => body)
const field = (name: string) => screen.getByRole('textbox', { name })

describe('настройки', () => {
  it('неизвестный раздел ведёт к первому', async () => {
    await open('nonsense')
    expect(await screen.findByRole('heading', { name: 'Папки' })).toBeTruthy()
  })

  it('каждое изменение сохраняется сразу, и это видно', async () => {
    const { api, user } = await open('live')
    expect(screen.queryByText('Сохранено')).toBeNull()
    await user.click(screen.getByRole('switch', { name: 'Начинать мониторинг при запуске' }))
    expect(await screen.findByText('Сохранено')).toBeTruthy()
    await user.click(screen.getByRole('radio', { name: 'Создавать клипы' }))
    await waitFor(() =>
      expect(patches(api)).toEqual([{ live: { autostart: true } }, { live: { automation: 'create' } }]),
    )
  })

  it('отказ backend объяснён рядом с полем, прежнее значение остаётся', async () => {
    const refusal = new Refusal('settings_invalid', {
      fields: [{ path: 'live', code: 'live_buffer_too_short', message: '', params: { needed: 70 } }],
    })
    const { user } = await open('live', { 'PATCH /api/settings': () => refusal })
    await user.clear(field('Буфер записи'))
    await user.type(field('Буфер записи'), '30{Enter}')
    expect((await screen.findByRole('alert')).textContent).toBe(
      'Буфер должен вмещать весь клип с запасом: не меньше 70 с.',
    )
    expect(field('Буфер записи')).toHaveProperty('value', '120')
  })

  it('потеря связи при сохранении не остаётся незамеченной', async () => {
    const { user } = await open('live', {
      'PATCH /api/settings': () => {
        throw new TypeError('Failed to fetch')
      },
    })
    await user.click(screen.getByRole('switch', { name: 'Начинать мониторинг при запуске' }))
    expect((await screen.findByRole('alert')).textContent).toBe('Нет связи с локальным модулем.')
  })

  it('изменённое значение можно вернуть к стандартному', async () => {
    const { user } = await open('video')
    expect(screen.queryByRole('button', { name: 'Вернуть стандартное значение' })).toBeNull()
    await user.click(screen.getByRole('radio', { name: '30' }))
    await user.click(await screen.findByRole('button', { name: 'Вернуть стандартное значение' }))
    await waitFor(() => expect(useSettings.getState().view?.values.video.fps).toBe(60))
    expect(screen.queryByRole('button', { name: 'Вернуть стандартное значение' })).toBeNull()
  })

  it('битрейт вручную начинается с разумного значения и возвращается к автоматическому', async () => {
    const { api, user } = await open('video')
    const mode = within(screen.getByRole('radiogroup', { name: 'Битрейт' }))
    await user.click(mode.getByRole('radio', { name: 'Вручную' }))
    expect(await screen.findByRole('textbox', { name: 'Битрейт' })).toHaveProperty('value', '16')
    await user.click(mode.getByRole('radio', { name: 'Автоматически' }))
    await waitFor(() =>
      expect(patches(api)).toEqual([{ video: { bitrate_mbps: 16 } }, { video: { bitrate_mbps: null } }]),
    )
  })

  it('раздел сбрасывается только после подтверждения', async () => {
    const { api, user } = await open('performance')
    expect(screen.queryByRole('button', { name: 'Сбросить раздел' })).toBeNull()
    await user.click(screen.getByRole('switch', { name: 'Использовать видеокарту' }))

    await user.click(await screen.findByRole('button', { name: 'Сбросить раздел' }))
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Отмена' }))
    expect(api.sent('POST /api/settings/reset')).toHaveLength(0)

    await user.click(screen.getByRole('button', { name: 'Сбросить раздел' }))
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Сбросить' }))
    await waitFor(() => expect(useSettings.getState().view?.values.performance.use_gpu).toBe(true))
    expect(api.sent('POST /api/settings/reset').map(({ body }) => body)).toEqual([{ section: 'performance' }])
  })

  it('доли весов считаются от их суммы', async () => {
    await open('ai')
    const weights = within(screen.getByRole('region', { name: 'Веса сигналов' }))
    expect(weights.getAllByText(/^\d+ %$/).map(({ textContent }) => textContent)).toEqual([
      '25 %',
      '20 %',
      '20 %',
      '15 %',
      '10 %',
      '10 %',
    ])
  })
})

describe('папки хранения', () => {
  const change = (name: string) => screen.findByRole('button', { name: `Изменить: ${name}` })

  it('новая папка выбирается системным диалогом и сохраняется', async () => {
    const { api, user } = await open('storage')
    bridge.pickFolder.mockResolvedValue('D:\\Клипы')
    await user.click(await change('Готовые клипы'))
    expect(await screen.findByText('D:\\Клипы')).toBeTruthy()
    expect(bridge.pickFolder).toHaveBeenCalledWith({
      title: 'Выберите папку: Готовые клипы',
      current: DEFAULTS.storage.clips_dir,
    })
    expect(patches(api)).toEqual([{ storage: { clips_dir: 'D:\\Клипы' } }])
    await waitFor(() => expect(api.sent('GET /api/storage')).toHaveLength(2))
  })

  it('отмена диалога ничего не меняет', async () => {
    const { api, user } = await open('storage')
    await user.click(await change('Проекты'))
    expect(patches(api)).toEqual([])
  })

  it('непригодная папка отклоняется с объяснением', async () => {
    const refusal = new Refusal('folder_protected', { details: { path: 'C:\\Windows' } })
    const { user } = await open('storage', { 'PATCH /api/settings': () => refusal })
    bridge.pickFolder.mockResolvedValue('C:\\Windows')
    await user.click(await change('Проекты'))
    expect((await screen.findByRole('alert')).textContent).toBe(
      'Системную папку использовать нельзя: C:\\Windows',
    )
    expect(screen.getByText(DEFAULTS.storage.projects_dir)).toBeTruthy()
  })

  it('пропавшую папку можно создать', async () => {
    let missing = true
    const { user } = await open('storage', {
      'GET /api/storage': () => folders(missing ? { exports_dir: { status: 'missing' } } : {}),
      'POST /api/storage/exports_dir': () => {
        missing = false
        return folders().exports_dir
      },
    })
    expect(await screen.findByText('Не найдена')).toBeTruthy()
    await user.click(screen.getByRole('button', { name: 'Создать папку' }))
    await waitFor(() => expect(screen.queryByText('Не найдена')).toBeNull())
  })

  it('о папке, которую отправляет в интернет OneDrive, предупреждает', async () => {
    await open('storage', { 'GET /api/storage': () => folders({ clips_dir: { cloud: 'OneDrive' } }) })
    const warning = await screen.findByText(/^OneDrive отправляет эту папку в интернет/)
    expect(warning.parentElement?.textContent).toContain('Готовые клипы')
  })

  it('недоступную папку открыть нельзя', async () => {
    await open('storage', {
      'GET /api/storage': () => folders({ clips_dir: { status: 'drive_missing', free_bytes: null } }),
    })
    expect(await screen.findByText('Диск не подключён')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Открыть: Готовые клипы' })).toHaveProperty('disabled', true)
    expect(screen.getByRole('button', { name: 'Открыть: Проекты' })).toHaveProperty('disabled', false)
  })
})
