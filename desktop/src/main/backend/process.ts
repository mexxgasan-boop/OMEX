import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { dirname, join } from 'node:path'
import { createInterface } from 'node:readline'
import { setTimeout as sleep } from 'node:timers/promises'
import type { BackendFailure } from '../../shared/bridge'
import type { Logger } from '../logger'
import { parseMessage } from './messages'
import type { BackendCommand } from './runtime'

export interface LaunchParameters {
  data_dir: string
  /** null — папку «Видео» найдёт backend. */
  videos_dir: string | null
  allowed_origins: string[]
  log_level?: 'debug' | 'info' | 'warning'
}

export interface BackendConnection {
  port: number
  /** Действует только для одного запуска backend. В окно не передаётся. */
  token: string
}

export type StartResult =
  | { ok: true; connection: BackendConnection; version: string }
  | { ok: false; failure: BackendFailure; permanent: boolean }

const STDERR_TAIL = 20

/** Один запуск backend: рукопожатие, ожидание завершения, остановка. */
export class BackendProcess {
  /** Код завершения; null — процесс убит или не запустился. */
  readonly exited: Promise<number | null>

  readonly #child: ChildProcessWithoutNullStreams
  readonly #token = randomBytes(32).toString('base64url')
  readonly #firstLine: Promise<string | null>
  readonly #errors: string[] = []
  readonly #log: Logger
  readonly #command: BackendCommand
  #running = true
  #spawnError: NodeJS.ErrnoException | null = null

  constructor(command: BackendCommand, parameters: LaunchParameters, log: Logger) {
    this.#log = log
    this.#command = command
    const child = spawn(command.executable, command.args, {
      cwd: dirname(command.executable),
      stdio: 'pipe',
      windowsHide: true,
    })
    this.#child = child
    this.exited = new Promise((resolve) => {
      child.once('exit', (code) => {
        this.#running = false
        resolve(code)
      })
      child.once('error', (error) => {
        this.#running = child.pid !== undefined
        this.#spawnError = error
        resolve(null)
      })
    })
    this.#firstLine = new Promise((resolve) => {
      const lines = createInterface({ input: child.stdout })
      lines.on('line', resolve)
      lines.on('close', () => resolve(null))
      void this.exited.then(() => {
        if (this.#spawnError) resolve(null)
      })
    })
    createInterface({ input: child.stderr }).on('line', (line) => {
      log.warn(`stderr: ${line}`)
      this.#errors.push(line)
      if (this.#errors.length > STDERR_TAIL) this.#errors.shift()
    })
    // Запись в канал уже завершившегося процесса — обычное дело при сбое, о нём сообщит exited.
    child.stdin.on('error', (error) => log.debug('Канал управления закрыт:', error.message))
    const config = { ...parameters, ffmpeg_dir: command.ffmpegDir, token: this.#token }
    child.stdin.write(`${JSON.stringify(config)}\n`)
  }

  async start(timeoutMs: number): Promise<StartResult> {
    const line = await Promise.race([this.#firstLine, sleep(timeoutMs, 'timeout' as const, { ref: false })])
    if (line === 'timeout') {
      return this.#failed('timeout', `нет ответа за ${timeoutMs / 1000} с`)
    }
    const message = line === null ? null : parseMessage(line)
    if (message?.event === 'ready') {
      const { port, version } = message
      return { ok: true, connection: { port, token: this.#token }, version }
    }
    if (message?.event === 'fatal') {
      return { ok: false, failure: message.failure, permanent: true }
    }
    if (this.#spawnError?.code === 'ENOENT') {
      return this.#failed('not_installed', this.#spawnError.message, { path: this.#command.executable })
    }
    if (line !== null) return this.#failed('not_started', 'непонятный ответ backend')
    return this.#failed('not_started', this.#spawnError?.message ?? 'процесс завершился при запуске', {
      exit_code: await this.exited,
    })
  }

  /** Просит завершиться; если за отведённое время не вышло — завершает принудительно. */
  async stop(timeoutMs: number): Promise<void> {
    if (!this.#running) return
    if (this.#child.stdin.writable) this.#child.stdin.end('{"cmd":"shutdown"}\n')
    if (await this.#exitsWithin(timeoutMs)) return
    this.#log.warn('Backend не остановился сам, завершаю принудительно')
    this.#kill()
    if (!(await this.#exitsWithin(3000))) this.#log.error('Процесс backend не удалось завершить')
  }

  #failed(code: string, message: string, details: BackendFailure['details'] = {}): StartResult {
    const output = this.#errors.slice(-5).join('\n')
    return {
      ok: false,
      failure: { code, message, details: output ? { ...details, output } : details },
      permanent: false,
    }
  }

  async #exitsWithin(timeoutMs: number): Promise<boolean> {
    return Promise.race([this.exited.then(() => true), sleep(timeoutMs, false, { ref: false })])
  }

  #kill(): void {
    const { pid } = this.#child
    if (process.platform === 'win32' && pid !== undefined) {
      // Вместе с backend завершаются и запущенные им FFmpeg.
      const taskkill = join(process.env.SystemRoot ?? 'C:\\Windows', 'System32', 'taskkill.exe')
      spawn(taskkill, ['/PID', String(pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true }).once(
        'error',
        () => this.#child.kill('SIGKILL'),
      )
    } else {
      this.#child.kill('SIGKILL')
    }
  }
}
