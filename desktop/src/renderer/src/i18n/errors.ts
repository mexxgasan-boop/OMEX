import type { TFunction } from 'i18next'
import type { BackendFailure } from '../../../shared/bridge'
import type { ApiError } from '../api/client'
import { ru } from './ru'

type FieldCode = keyof typeof ru.error.field
type ErrorCode = Exclude<keyof typeof ru.error, 'field' | 'openFolder' | 'showRecording'>
type FailureCode = keyof typeof ru.failure

/** Набор подстановок зависит от кода, который известен только при выполнении: в типах i18next этого не выразить. */
type Translate = (
  key: `error.${ErrorCode}` | `error.field.${FieldCode}` | `failure.${FailureCode}`,
  values: object,
) => string

/** Текст ошибки API на языке пользователя. Неизвестный код показывается с исходным сообщением. */
export function describeError(t: TFunction, error: ApiError): string {
  const translate = t as unknown as Translate
  const field = error.fields[0]
  if (field) {
    const code = field.code in ru.error.field ? (field.code as FieldCode) : 'other'
    return translate(`error.field.${code}`, field.params)
  }
  const code = error.code in ru.error ? (error.code as ErrorCode) : 'other'
  return translate(`error.${code}`, { ...error.details, message: error.message })
}

export function describeFailure(t: TFunction, { code, message, details }: BackendFailure): string {
  const known = code in ru.failure ? (code as FailureCode) : 'other'
  return (t as unknown as Translate)(`failure.${known}`, { ...details, message })
}
