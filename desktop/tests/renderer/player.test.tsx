import { act, cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Recording } from '../../src/renderer/src/api/types'
import { useProjects } from '../../src/renderer/src/state/projects'
import { openApp } from './open-app'
import { fakeBridge, PORT, project, resetStores } from './support'

// jsdom не проигрывает видео: здесь проверяется, чем управляет страница, а само воспроизведение — в tests/e2e.
const play = vi.fn(() => Promise.resolve())
const pause = vi.fn()
const load = vi.fn()

beforeEach(() => {
  resetStores()
  fakeBridge()
  for (const mock of [play, pause, load]) mock.mockClear()
  Object.assign(HTMLMediaElement.prototype, { play, pause, load })
})
afterEach(() => vi.useRealTimers())

const URL = `http://127.0.0.1:${PORT}/api/projects/1`
const video = () => screen.getByTestId<HTMLVideoElement>('video')
const shown = () => screen.getByTestId('position').textContent
const wait = (ms: number) => act(() => void vi.advanceTimersByTime(ms))
const press = (code: string, target: Element = document.body) => fireEvent.keyDown(target, { code })

const open = (recording: Partial<Recording> = {}) =>
  openApp('/history/1', {
    'GET /api/projects': () => [project(1, { recording })],
    'POST /api/projects/1/open': () => project(1, { recording }),
    'DELETE /api/projects/1': () => undefined,
  })

/** Запись дошла до этого места внутри своего источника. */
function reach(seconds: number) {
  video().currentTime = seconds
  fireEvent.timeUpdate(video())
}

const loaded = (videoWidth: number) => {
  Object.defineProperty(video(), 'videoWidth', { value: videoWidth, configurable: true })
  fireEvent.loadedMetadata(video())
}

describe('что показывает окно', () => {
  it('сам файл, если его формат окну знаком', async () => {
    await open()
    expect(video().src).toBe(`${URL}/video?v=v1#t=0`)
    loaded(1920)
    expect(video().src).toBe(`${URL}/video?v=v1#t=0`)
    expect(screen.getByRole('status', { name: 'Видео загружается' })).toBeTruthy()
    fireEvent.canPlay(video())
    expect(screen.queryByRole('status', { name: 'Видео загружается' })).toBeNull()
  })

  it('лёгкую копию, если формат незнаком', async () => {
    await open({ playable: false })
    expect(video().src).toBe(`${URL}/preview?v=v1&start=0`)
  })

  it('копию, если в файле не нашлось картинки', async () => {
    await open()
    loaded(0)
    expect(video().src).toBe(`${URL}/preview?v=v1&start=0`)
  })

  it('копию с того же места, если файл перестал читаться, а не вышла и она — сообщение', async () => {
    const { user } = await open()
    fireEvent.click(video())
    reach(90)
    fireEvent.error(video())
    expect(video().src).toBe(`${URL}/preview?v=v1&start=90`)
    expect(video().autoplay).toBe(true)
    expect(screen.queryByText(/^Это место записи показать не удалось/)).toBeNull()

    fireEvent.error(video())
    const problem = screen.getByText(/^Это место записи показать не удалось/)
    load.mockClear()
    await user.click(
      within(problem.parentElement ?? document.body).getByRole('button', { name: 'Повторить' }),
    )
    expect(load).toHaveBeenCalledOnce()
    expect(screen.queryByText(/^Это место записи показать не удалось/)).toBeNull()
  })
})

describe('управление', () => {
  it('кнопка, щелчок по картинке и пробел запускают и останавливают', async () => {
    const { user } = await open()
    await user.click(screen.getByRole('button', { name: 'Воспроизвести' }))
    expect(play).toHaveBeenCalledOnce()
    fireEvent.play(video())
    expect(screen.getByRole('button', { name: 'Пауза' })).toBeTruthy()

    press('Space')
    expect(pause).toHaveBeenCalledOnce()
    fireEvent.pause(video())
    expect(screen.getByRole('button', { name: 'Воспроизвести' })).toBeTruthy()
    await user.click(video())
    expect(play).toHaveBeenCalledTimes(2)
  })

  it('стрелки перематывают на 5 секунд, не выходя за края записи', async () => {
    await open()
    press('ArrowLeft')
    expect(video().currentTime).toBe(0)
    reach(60)
    expect(shown()).toBe('1:00 / 2:00:00')
    press('ArrowRight')
    expect(video().currentTime).toBe(65)
    reach(7199)
    press('ArrowRight')
    expect(video().currentTime).toBeLessThan(7200)
  })

  it('в поле названия клавиши остаются буквами', async () => {
    const { user } = await open()
    await user.click(screen.getByRole('button', { name: 'Переименовать проект' }))
    press('Space', screen.getByRole('textbox', { name: 'Название проекта' }))
    press('KeyM', screen.getByRole('textbox', { name: 'Название проекта' }))
    expect(play).not.toHaveBeenCalled()
    expect(video().muted).toBe(false)
  })

  it('перемотка копии запрашивает новую один раз — когда нажатия закончились', async () => {
    await open({ playable: false })
    reach(10)
    vi.useFakeTimers()
    for (let count = 0; count < 3; count++) {
      press('ArrowRight')
      wait(200)
    }
    expect(shown()).toBe('0:25 / 2:00:00')
    // Прежняя копия ещё идёт, но стрелку времени назад не тянет.
    reach(11)
    expect(shown()).toBe('0:25 / 2:00:00')
    expect(video().src).toBe(`${URL}/preview?v=v1&start=0`)
    wait(50)
    expect(video().src).toBe(`${URL}/preview?v=v1&start=25`)
    // У новой копии своё время, и оно идёт с нуля.
    reach(2)
    expect(shown()).toBe('0:27 / 2:00:00')
  })

  it('у самого конца копия начинается чуть раньше: после последнего кадра она была бы пустой', async () => {
    await open({ playable: false })
    reach(7196)
    vi.useFakeTimers()
    press('ArrowRight')
    wait(250)
    expect(video().src).toBe(`${URL}/preview?v=v1&start=7198`)
    expect(shown()).toBe('1:59:58 / 2:00:00')
    // Дальше некуда, и стрелка вперёд не отбрасывает назад.
    reach(1.5)
    press('ArrowRight')
    wait(250)
    expect(shown()).toBe('1:59:59 / 2:00:00')
    // Если остановиться на этой секунде и вернуться позже, запись тоже откроется.
    cleanup()
    vi.useRealTimers()
    await open({ playable: false })
    expect(video().src).toBe(`${URL}/preview?v=v1&start=7198`)
    // Файл здесь перестал читаться: копия тоже начинается там, где есть что показать.
    cleanup()
    await open()
    reach(7199.5)
    fireEvent.error(video())
    expect(video().src).toBe(`${URL}/preview?v=v1&start=7198`)
  })

  it('повреждённое место открывается щелчком', async () => {
    const { user } = await open({ damage: [{ start_ms: 3_600_000, end_ms: 3_602_000 }] })
    await user.click(screen.getByRole('button', { name: '1:00:00 – 1:00:02' }))
    expect(video().currentTime).toBe(3600)
    // Пробел после этого запускает запись, а не нажимает ту же кнопку ещё раз.
    press('Space', document.activeElement ?? document.body)
    expect(play).toHaveBeenCalledOnce()
  })

  it('копия, которая оборвалась на повреждённом месте, продолжается за ним', async () => {
    const damage = [
      { start_ms: 60_000, end_ms: 64_000 },
      { start_ms: 7_196_000, end_ms: 7_200_000 },
    ]
    const { user } = await open({ playable: false, damage })
    await user.click(screen.getByRole('button', { name: 'Воспроизвести' }))
    vi.useFakeTimers()
    reach(60)
    fireEvent.ended(video())
    wait(250)
    expect(video().src).toBe(`${URL}/preview?v=v1&start=60.5`)
    expect(video().autoplay).toBe(true)
    // После второго места ничего нет: запись кончилась.
    reach(7135.5)
    fireEvent.ended(video())
    wait(250)
    expect(video().src).toBe(`${URL}/preview?v=v1&start=60.5`)
    expect(video().autoplay).toBe(false)
  })

  it('если о повреждении ещё неизвестно, за обрыв ведёт «Воспроизвести»', async () => {
    const { user } = await open({ playable: false })
    await user.click(screen.getByRole('button', { name: 'Воспроизвести' }))
    reach(60)
    fireEvent.ended(video())
    expect(video().autoplay).toBe(false)
    Object.defineProperty(video(), 'ended', { value: true, configurable: true })
    vi.useFakeTimers()
    fireEvent.click(screen.getByRole('button', { name: 'Воспроизвести' }))
    wait(250)
    expect(video().src).toBe(`${URL}/preview?v=v1&start=60.5`)
    expect(video().autoplay).toBe(true)
  })

  it('громкость и выключенный звук запоминаются', async () => {
    await open()
    fireEvent.keyDown(screen.getByRole('slider', { name: 'Громкость' }), { key: 'Home' })
    expect(video().muted).toBe(true)
    cleanup()
    await open()
    expect(video().muted).toBe(true)
    press('KeyM')
    expect(video()).toMatchObject({ muted: false, volume: 1 })
  })
})

it('уходя со страницы, отпускает запись сразу', async () => {
  await open({ playable: false })
  const element = video()
  cleanup()
  expect(element.hasAttribute('src')).toBe(false)
  expect(load).toHaveBeenCalledOnce()
})

describe('место просмотра', () => {
  it('запоминается и для файла, и для копии', async () => {
    await open()
    reach(90)
    cleanup()
    await open()
    expect(video().src).toBe(`${URL}/video?v=v1#t=90`)
    expect(shown()).toBe('1:30 / 2:00:00')
    cleanup()
    await open({ playable: false })
    expect(video().src).toBe(`${URL}/preview?v=v1&start=90`)
  })

  it('забывается, когда запись досмотрена', async () => {
    await open()
    // Дорожки часто кончаются чуть раньше, чем сказано в самом файле.
    reach(7199)
    fireEvent.ended(video())
    cleanup()
    await open()
    expect(video().src).toBe(`${URL}/video?v=v1#t=0`)
  })

  it('удаляется вместе с проектом', async () => {
    const { user } = await open()
    reach(90)
    await user.click(screen.getByRole('button', { name: 'Удалить проект' }))
    await user.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Удалить проект' }))
    await waitFor(() => expect(screen.queryByTestId('video')).toBeNull())
    expect(Object.keys(localStorage).filter((key) => key.startsWith('position'))).toEqual([])
  })

  it('после конца «Воспроизвести» начинает сначала', async () => {
    const { user } = await open()
    await user.click(screen.getByRole('button', { name: 'Воспроизвести' }))
    reach(7200)
    fireEvent.ended(video())
    Object.defineProperty(video(), 'ended', { value: true, configurable: true })
    await user.click(screen.getByRole('button', { name: 'Воспроизвести' }))
    expect(video().currentTime).toBe(0)
    expect(play).toHaveBeenCalledTimes(2)
  })
})

it('вместо пропавшего файла — где он был и как указать новое место', async () => {
  await open()
  act(() => useProjects.setState({ items: [project(1, { recording: { missing: true } })] }))
  expect(screen.queryByTestId('video')).toBeNull()
  expect(screen.getByRole('button', { name: 'Указать новое место' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Показать файл в папке' })).toBeNull()
})
