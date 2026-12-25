import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { BackendState } from '../../src/shared/bridge'
import { BackendSupervisor, type Timings } from '../../src/main/backend/supervisor'
import { silentLogger } from './support'

const FAKE = join(import.meta.dirname, '../fixtures/fake-backend.mjs')
const FAST: Partial<Timings> = { start: 5_000, stop: 2_000, retry: [10, 10], stable: 60_000 }

let folder: string
let running: BackendSupervisor[] = []

beforeEach(() => {
  folder = mkdtempSync(join(tmpdir(), 'mexedit-'))
})

afterEach(async () => {
  await Promise.all(running.map((supervisor) => supervisor.stop()))
  running = []
  rmSync(folder, { recursive: true, force: true })
})

function launch(scenario: string, timings: Partial<Timings> = {}, executable = process.execPath) {
  const trace = join(folder, 'trace.txt')
  const supervisor = new BackendSupervisor({
    command: { executable, args: [FAKE, scenario, trace], ffmpegDir: null },
    parameters: { data_dir: folder, videos_dir: folder, allowed_origins: ['app://mexedit'] },
    log: silentLogger,
    timings: { ...FAST, ...timings },
  })
  const states: BackendState[] = []
  supervisor.on('state', (state) => states.push(state))
  running.push(supervisor)
  supervisor.start()
  return { supervisor, states, trace: () => readFileSync(trace, 'utf8') }
}

const phase = (supervisor: BackendSupervisor, expected: BackendState['phase'], timeout = 10_000) =>
  vi.waitFor(() => expect(supervisor.state.phase).toBe(expected), { timeout, interval: 5 })

describe('запуск backend', () => {
  it('передаёт параметры через stdin и сообщает порт', async () => {
    const { supervisor, states, trace } = launch('ready')
    await phase(supervisor, 'ready')
    expect(states.map((state) => state.phase)).toEqual(['starting', 'ready'])
    expect(supervisor.state).toMatchObject({ version: '1.2.3' })

    const config = JSON.parse(trace().replace(/^config /, '')) as Record<string, unknown>
    expect(config).toMatchObject({ data_dir: folder, ffmpeg_dir: null, allowed_origins: ['app://mexedit'] })
    expect(config.token).toBe(supervisor.connection?.token)
    expect(String(config.token).length).toBeGreaterThanOrEqual(43)
  })

  it('не раскрывает токен в состоянии, которое получает окно', async () => {
    const { supervisor, states } = launch('ready')
    await phase(supervisor, 'ready')
    expect(JSON.stringify(states)).not.toContain(supervisor.connection?.token)
  })

  it('передаёт причину отказа и не повторяет безнадёжный запуск', async () => {
    const { supervisor, states } = launch('fatal')
    await phase(supervisor, 'failed')
    expect(states.map((state) => state.phase)).toEqual(['starting', 'failed'])
    expect(supervisor.state).toEqual({
      phase: 'failed',
      failure: { code: 'database_corrupted', message: 'повреждена', details: { path: 'C:\\x.db' } },
    })
  })

  it('сразу показывает ошибку, если процесс умер при первом запуске', async () => {
    const { supervisor } = launch('dies')
    await phase(supervisor, 'failed')
    expect(supervisor.state).toMatchObject({
      failure: { code: 'not_started', details: { exit_code: 1, output: 'ImportError: DLL load failed' } },
    })
  })

  it.each([
    ['silent', 'timeout'],
    ['garbage', 'not_started'],
  ])('сценарий %s: код %s, процесс не остаётся в памяти', async (scenario, code) => {
    const { supervisor } = launch(scenario, { start: 400 })
    await phase(supervisor, 'failed')
    expect(supervisor.state).toMatchObject({ failure: { code } })
    expect(supervisor.connection).toBeNull()
  })

  it('сообщает, что файлов backend нет', async () => {
    const missing = join(folder, 'нет', 'python.exe')
    const { supervisor } = launch('ready', {}, missing)
    await phase(supervisor, 'failed')
    expect(supervisor.state).toMatchObject({ failure: { code: 'not_installed', details: { path: missing } } })
  })
})

describe('сбои и остановка', () => {
  it('поднимает backend после сбоя с новым портом и токеном', async () => {
    const { supervisor, states } = launch('crashes-once')
    await phase(supervisor, 'ready')
    const before = supervisor.connection
    await vi.waitFor(() => expect(states.map((s) => s.phase)).toContain('restarting'), { timeout: 5_000 })
    await phase(supervisor, 'ready')
    expect(states.map((state) => state.phase)).toEqual(['starting', 'ready', 'restarting', 'ready'])
    expect(supervisor.connection?.token).not.toBe(before?.token)
  })

  it('сдаётся, если backend падает снова и снова, и запускается по просьбе', async () => {
    const { supervisor, states } = launch('crashes-always')
    await phase(supervisor, 'failed')
    expect(supervisor.state).toMatchObject({ failure: { code: 'crashed' } })
    expect(states.filter((state) => state.phase === 'ready')).toHaveLength(3)
    await supervisor.restart()
    expect(supervisor.state.phase).toBe('starting')
  })

  it('останавливает командой', async () => {
    const { supervisor, trace } = launch('ready')
    await phase(supervisor, 'ready')
    await supervisor.stop()
    expect(supervisor.state).toEqual({ phase: 'stopped' })
    expect(supervisor.connection).toBeNull()
    expect(trace()).toContain('command {"cmd":"shutdown"}')
  })

  it('завершает принудительно, если backend не слушается', async () => {
    const { supervisor } = launch('stubborn', { stop: 200 })
    await phase(supervisor, 'ready')
    const started = performance.now()
    await supervisor.stop()
    expect(performance.now() - started).toBeLessThan(3_000)
    expect(supervisor.state.phase).toBe('stopped')
  })

  it('прерывает ожидание перед перезапуском', async () => {
    const { supervisor } = launch('crashes-always', { retry: [60_000] })
    await phase(supervisor, 'restarting')
    await supervisor.stop()
    expect(supervisor.state.phase).toBe('stopped')
  })
})
