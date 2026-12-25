import type { ru } from './ru'

type PluralSuffix = '_one' | '_few' | '_many' | '_other'
type IsPlural<K> = K extends `${string}${PluralSuffix}` ? true : false

/**
 * Структура русского текста — образец для других языков: пропущенная строка не пройдёт проверку типов.
 * Формы множественного числа у языков разные, поэтому их набор сверяет тест.
 */
type Shape<T> = T extends string
  ? string
  : T extends readonly string[]
    ? { readonly [K in keyof T]: string }
    : { readonly [K in keyof T as IsPlural<K> extends true ? never : K]: Shape<T[K]> } & {
        readonly [K in keyof T as IsPlural<K> extends true ? K : never]?: string
      }

export type Translation = Shape<typeof ru>
