import createClient, { type Client } from 'openapi-fetch'
import type { paths } from './schema'
import type { ErrorInfo, Project } from './types'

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

/**
 * Адрес обложки, самой записи или её лёгкой копии для <img> и <video>.
 *
 * Файл у проекта может смениться: например, OBS переложил MKV в MP4. Поэтому в адресе есть и приметы
 * содержимого: по одному номеру проекта браузер показал бы прежний файл, который ещё помнит.
 */
export const contentUrl = (
  port: number,
  { id, recording }: Project,
  content: 'cover' | 'video' | 'preview',
) => `http://127.0.0.1:${port}/api/projects/${id}/${content}?v=${recording.version}`

interface Answer<T> {
  data?: T
  error?: unknown
  response: Response
}

/** Выполняет запрос и возвращает данные; любой неуспех превращает в ApiError. */
export async function api<T>(call: (client: Api) => Promise<Answer<T>>): Promise<T> {
  if (!client) throw offline('backend не запущен')
  let answer: Answer<T>
  try {
    answer = await call(client)
  } catch (error) {
    throw offline(String(error))
  }
  if (answer.response.ok) return answer.data as T
  throw isErrorBody(answer.error) ? new ApiError(answer.error.error) : offline('непонятный ответ backend')
}

function offline(message: string): ApiError {
  return new ApiError({ code: 'backend_unavailable', message, details: {}, fields: [] })
}

function isErrorBody(body: unknown): body is { error: ErrorInfo } {
  return typeof body === 'object' && body !== null && 'error' in body && typeof body.error === 'object'
}
