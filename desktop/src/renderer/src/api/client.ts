import createClient, { type Client } from 'openapi-fetch'
import type { paths } from './schema'
import type { ErrorInfo } from './types'

type Api = Client<paths>

/** Ошибка с машинным кодом. Текст для пользователя подбирает i18n/errors.ts. */
export class ApiError extends Error {
  override readonly name = 'ApiError'
  readonly code: string
  readonly details: ErrorInfo['details']
  readonly fields: ErrorInfo['fields']

  constructor({ code, message, details, fields }: ErrorInfo) {
    super(message)
    this.code = code
    this.details = details
    this.fields = fields
  }
}

let client: Api | null = null

/** Порт меняется при каждом запуске backend; null — backend не работает. */
export function setApiPort(port: number | null): void {
  client = port === null ? null : createClient<paths>({ baseUrl: `http://127.0.0.1:${port}` })
}

/** Выполняет запрос и возвращает данные; любой неуспех превращает в ApiError. */
export async function api<T>(call: (client: Api) => Promise<{ data?: T; error?: unknown }>): Promise<T> {
  if (!client) throw offline('backend не запущен')
  let result: { data?: T; error?: unknown }
  try {
    result = await call(client)
  } catch (error) {
    throw offline(String(error))
  }
  if (result.data !== undefined) return result.data
  throw isErrorBody(result.error) ? new ApiError(result.error.error) : offline('непонятный ответ backend')
}

function offline(message: string): ApiError {
  return new ApiError({ code: 'backend_unavailable', message, details: {}, fields: [] })
}

function isErrorBody(body: unknown): body is { error: ErrorInfo } {
  return typeof body === 'object' && body !== null && 'error' in body && typeof body.error === 'object'
}
