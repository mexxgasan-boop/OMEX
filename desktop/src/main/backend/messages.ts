import type { BackendFailure } from '../../shared/bridge'

/** Первая и единственная строка, которую backend пишет в stdout (core/control.py). */
export type BackendMessage =
  { event: 'ready'; port: number; version: string } | { event: 'fatal'; failure: BackendFailure }

export function parseMessage(line: string): BackendMessage | null {
  let data: unknown
  try {
    data = JSON.parse(line)
  } catch {
    return null
  }
  if (typeof data !== 'object' || data === null) return null
  const { event, port, version, code, message, details } = data as Record<string, unknown>
  if (event === 'ready' && isPort(port) && typeof version === 'string') return { event, port, version }
  if (event === 'fatal' && typeof code === 'string' && typeof message === 'string') {
    return {
      event,
      failure: { code, message, details: (details ?? {}) as BackendFailure['details'] },
    }
  }
  return null
}

function isPort(value: unknown): value is number {
  return Number.isInteger(value) && (value as number) > 0 && (value as number) < 65536
}
