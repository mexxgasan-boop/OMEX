import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { followBackend, useBackend } from '../../src/renderer/src/state/backend'
import { useProjects } from '../../src/renderer/src/state/projects'
import { useSettings } from '../../src/renderer/src/state/settings'
import { DEFAULTS, fakeApi, fakeBridge, job, project, resetStores } from './support'

class FakeSocket {
  static opened: FakeSocket[] = []
  onopen: (() => void) | null = null
  onmessage: ((message: { data: string }) => void) | null = null
  onclose: (() => void) | null = null
  closed = false
  readonly url: string

  constructor(url: string) {
    this.url = url
    FakeSocket.opened.push(this)
  }

  close() {
    this.closed = true
    this.onclose?.()
  }

  receive(event: unknown) {
    this.onmessage?.({ data: JSON.stringify(event) })
  }
}

const ready = (port: number) => ({ phase: 'ready', port, version: '0.1.0' }) as const
const METRICS = { cpu_percent: 30, gpu_percent: 5, memory_percent: 50 }

let unfollow: () => void

beforeEach(() => {
  vi.useFakeTimers()
  vi.stubGlobal('WebSocket', FakeSocket)
  FakeSocket.opened = []
  resetStores()
})

afterEach(() => {
  unfollow()
  vi.useRealTimers()
})

describe('связь окна с backend', () => {
  it('после запуска загружает настройки и показывает нагрузку', async () => {
    const api = fakeApi()
    const { bridge, announce } = fakeBridge()
    unfollow = followBackend(bridge)
    await vi.advanceTimersByTimeAsync(0)
    expect(useBackend.getState().state.phase).toBe('starting')
    expect(FakeSocket.opened).toHaveLength(0)

    announce(ready(5000))
    const [socket] = FakeSocket.opened
    expect(socket?.url).toBe('ws://127.0.0.1:5000/api/events')
    await vi.waitFor(() => expect(useSettings.getState().view?.values).toEqual(DEFAULTS))
    expect(api.sent('GET /api/settings')).toHaveLength(1)

    socket?.onopen?.()
    socket?.receive({ type: 'system.metrics', data: METRICS })
    expect(useBackend.getState()).toMatchObject({ online: true, metrics: METRICS })
  })

  it('окно, открытое позже backend, узнаёт его состояние само', async () => {
    fakeApi()
    const { bridge } = fakeBridge(ready(5000))
    unfollow = followBackend(bridge)
    await vi.advanceTimersByTimeAsync(0)
    expect(useBackend.getState().state).toEqual(ready(5000))
  })

  it('уведомление новее запоздавшего ответа', async () => {
    fakeApi()
    const { bridge, announce } = fakeBridge({ phase: 'starting' })
    unfollow = followBackend(bridge)
    announce(ready(5000))
    await vi.advanceTimersByTimeAsync(0)
    expect(useBackend.getState().state).toEqual(ready(5000))
    expect(FakeSocket.opened).toHaveLength(1)
  })

  it('обрыв потока прячет устаревшие показания и ведёт к новому соединению', async () => {
    fakeApi()
    const { bridge, announce } = fakeBridge()
    unfollow = followBackend(bridge)
    announce(ready(5000))
    FakeSocket.opened[0]?.onopen?.()
    FakeSocket.opened[0]?.receive({ type: 'system.metrics', data: METRICS })

    FakeSocket.opened[0]?.onclose?.()
    expect(useBackend.getState()).toMatchObject({ online: false, metrics: null })
    await vi.advanceTimersByTimeAsync(1000)
    FakeSocket.opened[1]?.onopen?.()
    expect(useBackend.getState().online).toBe(true)
  })

  it('после перезапуска соединяется с новым портом и бросает старый', async () => {
    fakeApi()
    const { bridge, announce } = fakeBridge()
    unfollow = followBackend(bridge)
    announce(ready(5000))
    announce({ phase: 'restarting', attempt: 1 })
    expect(FakeSocket.opened[0]?.closed).toBe(true)

    announce(ready(6000))
    await vi.advanceTimersByTimeAsync(5000)
    expect(FakeSocket.opened.map(({ url }) => new URL(url).port)).toEqual(['5000', '6000'])
  })

  it('изменение настроек из другого места видно сразу', async () => {
    fakeApi()
    const { bridge, announce } = fakeBridge()
    unfollow = followBackend(bridge)
    announce(ready(5000))
    await vi.waitFor(() => expect(useSettings.getState().view).not.toBeNull())
    const changed = { ...DEFAULTS, interface: { language: 'en' } }
    FakeSocket.opened[0]?.receive({ type: 'settings.changed', data: changed })
    expect(useSettings.getState().view).toEqual({ values: changed, defaults: DEFAULTS })
  })

  it('проекты загружаются сами и обновляются событиями', async () => {
    let name = 'Стрим'
    const api = fakeApi({
      'GET /api/projects': () => [project(1, { check: job() })],
      'GET /api/projects/1': () =>
        project(1, { name, recording: { damage: [{ start_ms: 0, end_ms: 1000 }] } }),
    })
    const { bridge, announce } = fakeBridge()
    unfollow = followBackend(bridge)
    announce(ready(5000))
    const first = () => useProjects.getState().items?.[0]
    await vi.waitFor(() => expect(first()?.check?.status).toBe('queued'))

    const [socket] = FakeSocket.opened
    socket?.receive({ type: 'job.updated', data: job({ status: 'running', progress: 0.5, eta_seconds: 20 }) })
    expect(first()?.check).toMatchObject({ status: 'running', progress: 0.5 })

    name = 'Стрим в пятницу'
    socket?.receive({ type: 'project.changed', data: { id: 1 } })
    await vi.waitFor(() => expect(first()).toMatchObject({ name, recording: { damage: [{ end_ms: 1000 }] } }))
    expect(api.sent('GET /api/projects')).toHaveLength(1)
  })

  it('пропущенное до подключения к потоку событий узнаёт из списка', async () => {
    const waiting: ((items: unknown) => void)[] = []
    fakeApi({ 'GET /api/projects': () => new Promise((resolve) => waiting.push(resolve)) })
    const { bridge, announce } = fakeBridge()
    unfollow = followBackend(bridge)
    announce(ready(5000))
    await vi.waitFor(() => expect(waiting).toHaveLength(1))
    // Проверка закончилась, когда список уже прочитан, а поток ещё не открыт: события об этом не будет.
    FakeSocket.opened[0]?.onopen?.()
    waiting[0]?.([project(1, { check: job({ status: 'running', progress: 0.5 }) })])
    await vi.waitFor(() => expect(waiting).toHaveLength(2))
    waiting[1]?.([project(1)])
    await vi.waitFor(() => expect(useProjects.getState().items?.[0]?.check?.status).toBe('completed'))
  })

  it('при возвращении в окно заново смотрит, на месте ли файлы записей', async () => {
    let missing = false
    fakeApi({ 'GET /api/projects': () => [project(1, { recording: { missing } })] })
    const { bridge, announce } = fakeBridge()
    unfollow = followBackend(bridge)
    window.dispatchEvent(new Event('focus'))
    announce(ready(5000))
    const first = () => useProjects.getState().items?.[0]
    await vi.waitFor(() => expect(first()?.recording.missing).toBe(false))

    missing = true
    window.dispatchEvent(new Event('focus'))
    await vi.waitFor(() => expect(first()?.recording.missing).toBe(true))
  })

  it('если настройки не загрузились, причина попадает в журнал', async () => {
    fakeApi({
      'GET /api/settings': () => {
        throw new TypeError('Failed to fetch')
      },
    })
    const { bridge, announce } = fakeBridge()
    unfollow = followBackend(bridge)
    announce(ready(5000))
    await vi.waitFor(() => expect(bridge.log).toHaveBeenCalledOnce())
    expect(useSettings.getState().view).toBeNull()
  })
})
