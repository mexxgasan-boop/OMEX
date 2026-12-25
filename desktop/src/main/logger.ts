import { appendFileSync, mkdirSync, renameSync, rmSync, statSync } from 'node:fs'
import { dirname } from 'node:path'
import { inspect } from 'node:util'

export type LogLevel = 'debug' | 'info' | 'warn' | 'error'

export interface Logger {
  debug(...parts: unknown[]): void
  info(...parts: unknown[]): void
  warn(...parts: unknown[]): void
  error(...parts: unknown[]): void
  /** Тот же журнал с другим именем подсистемы. */
  scope(name: string): Logger
}

interface LoggerOptions {
  file: string
  maxBytes?: number
  backups?: number
  /** При разработке строки дублируются в консоль. */
  echo?: boolean
}

const MASK = '***'

/** Те же правила, что и в backend (core/logs.py): секрет узнаётся по окружению, а не по значению. */
const SECRETS: readonly [RegExp, string][] = [
  [/\b(bearer|oauth)([\s:]+)[\w\-.~+/]{8,}=*/gi, `$1$2${MASK}`],
  [
    /(["']?\b(?:access_token|refresh_token|id_token|client_secret|device_code|authorization|token|password)\b["']?)(\s*[:=]\s*)(["']?)(?!\*\*\*)(?!(?:bearer|oauth)\b)[^\s"'&,;}]+/gi,
    `$1$2$3${MASK}`,
  ],
]

export function redact(text: string): string {
  return SECRETS.reduce((result, [pattern, replacement]) => result.replace(pattern, replacement), text)
}

/** Журнал главного процесса и окна: одна строка на событие, ротация, вымарывание секретов. */
export function createLogger({
  file,
  maxBytes = 5 * 1024 * 1024,
  backups = 5,
  echo = false,
}: LoggerOptions): Logger {
  let ready = false

  function rotate(): void {
    const size = statSync(file, { throwIfNoEntry: false })?.size ?? 0
    if (size < maxBytes) return
    rmSync(`${file}.${backups}`, { force: true })
    for (let index = backups - 1; index >= 0; index--) {
      const from = index === 0 ? file : `${file}.${index}`
      if (statSync(from, { throwIfNoEntry: false })) renameSync(from, `${file}.${index + 1}`)
    }
  }

  function write(name: string, level: LogLevel, parts: unknown[]): void {
    const text = parts
      .map((part) => (typeof part === 'string' ? part : inspect(part, { depth: 4 })))
      .join(' ')
    const line = redact(`${timestamp(new Date())} | ${level.toUpperCase().padEnd(7)} | ${name} | ${text}`)
    if (echo) console[level](line)
    try {
      if (!ready) {
        mkdirSync(dirname(file), { recursive: true })
        ready = true
      }
      rotate()
      appendFileSync(file, `${line}\n`, 'utf8')
    } catch (error) {
      // Неисправный журнал не повод останавливать программу.
      if (!echo) console.error('Журнал недоступен:', error)
    }
  }

  function scoped(name: string): Logger {
    return {
      debug: (...parts) => write(name, 'debug', parts),
      info: (...parts) => write(name, 'info', parts),
      warn: (...parts) => write(name, 'warn', parts),
      error: (...parts) => write(name, 'error', parts),
      scope: (child) => scoped(`${name}.${child}`),
    }
  }

  return scoped('desktop')
}

/** Местное время в том же виде, что в журнале backend: файлы удобно читать вместе. */
function timestamp(date: Date): string {
  const two = (value: number) => String(value).padStart(2, '0')
  const day = `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}`
  const time = `${two(date.getHours())}:${two(date.getMinutes())}:${two(date.getSeconds())}`
  return `${day} ${time}.${String(date.getMilliseconds()).padStart(3, '0')}`
}
