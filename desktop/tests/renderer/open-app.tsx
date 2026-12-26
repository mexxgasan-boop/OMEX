import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { Check, Dashboard } from '../../src/renderer/src/api/types'
import { App } from '../../src/renderer/src/app'
import { connect, fakeApi } from './support'

export const EMPTY: Dashboard = {
  clips_found: 0,
  clips_ready: 0,
  exports_completed: 0,
  analyzed_ms: 0,
  recent_exports: [],
}

export const check = (
  id: Check['id'],
  status: Check['status'],
  code: string,
  details: Check['details'] = {},
) => ({ id, status, code, details }) satisfies Check

const GOOD = [
  check('memory', 'ok', 'ok', { bytes: 16 * 1024 ** 3 }),
  check('nvenc', 'ok', 'ok'),
  check('storage', 'ok', 'ok', { free_bytes: 57 * 1024 ** 3 }),
]

/** Приложение целиком, открытое на указанной странице: backend работает, вместо сети — готовые ответы. */
export async function openApp(path: string, answers: Parameters<typeof fakeApi>[0] = {}) {
  window.location.hash = `#${path}`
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
