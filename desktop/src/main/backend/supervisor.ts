import { EventEmitter } from 'node:events'
import { setTimeout as sleep } from 'node:timers/promises'
import type { BackendState } from '../../shared/bridge'
import type { Logger } from '../logger'
import { BackendProcess, type BackendConnection, type LaunchParameters } from './process'
import type { BackendCommand } from './runtime'

export interface Timings {
  start: number
  stop: number
  /** Паузы перед перезапусками. Их число — предел попыток подряд. */
  retry: readonly number[]
  /** Проработал столько — прежние сбои больше не считаются. */
  stable: number
}

const TIMINGS: Timings = {
  // Первый запуск после установки долгий: антивирус проверяет каждый файл.
  start: 90_000,
  // Открытым соединениям backend сам даёт 3 секунды.
  stop: 6_000,
  retry: [1_000, 3_000, 10_000],
  stable: 60_000,
}

interface Options {
  command: BackendCommand
  parameters: LaunchParameters
  log: Logger
  timings?: Partial<Timings>
}

/** Держит backend запущенным: поднимает после сбоя, останавливает вместе с приложением. */
export class BackendSupervisor extends EventEmitter<{ state: [BackendState] }> {
  readonly #options: Options
  readonly #timings: Timings
  #state: BackendState = { phase: 'stopped' }
  #connection: BackendConnection | null = null
  #abort = new AbortController()
  #run: Promise<void> | null = null

  constructor(options: Options) {
    super()
    this.#options = options
    this.#timings = { ...TIMINGS, ...options.timings }
  }

  get state(): BackendState {
    return this.#state
  }

  /** Адрес и токен работающего backend. Меняются при каждом запуске. */
  get connection(): BackendConnection | null {
    return this.#connection
  }

  start(): void {
    if (this.#run) return
    this.#abort = new AbortController()
    this.#run = this.#supervise(this.#abort.signal).finally(() => {
      this.#run = null
    })
  }

  async stop(): Promise<void> {
    this.#abort.abort()
    await this.#run
    this.#setState({ phase: 'stopped' })
  }

  async restart(): Promise<void> {
    this.#options.log.info('Перезапуск по просьбе пользователя')
    await this.stop()
    this.start()
  }

  async #supervise(signal: AbortSignal): Promise<void> {
    const { command, parameters, log } = this.#options
    const { retry, stable, start, stop } = this.#timings
    let failures = 0
    let worked = false
    this.#setState({ phase: 'starting' })

    while (!signal.aborted) {
      const backend = new BackendProcess(command, parameters, log)
      const stopBackend = () => backend.stop(stop)
      const onAbort = () => void stopBackend()
      signal.addEventListener('abort', onAbort, { once: true })
      try {
        const result = await backend.start(start)
        if (isAborted(signal)) {
          await stopBackend()
          return
        }
        if (result.ok) {
          worked = true
          const since = performance.now()
          this.#connection = result.connection
          log.info(`Готов: версия ${result.version}, порт ${result.connection.port}`)
          this.#setState({ phase: 'ready', port: result.connection.port, version: result.version })
          const code = await backend.exited
          this.#connection = null
          if (isAborted(signal)) return
          if (performance.now() - since >= stable) failures = 0
          log.error(`Неожиданное завершение, код ${code ?? 'нет'}`)
        } else {
          await stopBackend()
          log.error(`Запуск не удался: ${result.failure.code} (${result.failure.message})`)
          // Если программа ещё ни разу не заработала, повторы лишь оттянут сообщение о причине.
          if (result.permanent || !worked) {
            this.#setState({ phase: 'failed', failure: result.failure })
            return
          }
        }
      } finally {
        signal.removeEventListener('abort', onAbort)
      }

      const pause = retry[failures]
      if (pause === undefined) {
        const message = `backend завершился аварийно ${failures + 1} раз подряд`
        log.error(message)
        this.#setState({ phase: 'failed', failure: { code: 'crashed', message, details: {} } })
        return
      }
      failures += 1
      this.#setState({ phase: 'restarting', attempt: failures })
      await sleep(pause, undefined, { signal }).catch(() => undefined)
    }
  }

  #setState(state: BackendState): void {
    this.#state = state
    this.emit('state', state)
  }
}

/** Отдельная функция: TypeScript считает, что после проверки в условии цикла сигнал уже не изменится. */
function isAborted(signal: AbortSignal): boolean {
  return signal.aborted
}
