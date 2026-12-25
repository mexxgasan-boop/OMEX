import { describe, expect, it } from 'vitest'
import { en } from '../../src/renderer/src/i18n/en'
import { ru } from '../../src/renderer/src/i18n/ru'

/** Формы, которые есть в русском и английском. */
const PLURAL = /_(one|few|many|other)$/

/** Все тексты в виде «путь → строка». */
function flatten(node: unknown, path = ''): Map<string, string> {
  if (typeof node === 'string') return new Map([[path, node]])
  return new Map(
    Object.entries(node as object).flatMap(([name, child]) => [
      ...flatten(child, path ? `${path}.${name}` : name),
    ]),
  )
}

const texts = { ru: flatten(ru), en: flatten(en) }
const LANGUAGES = ['ru', 'en'] as const

const placeholders = (text: string) => [...text.matchAll(/{{(\w+)}}/g)].map(([, name]) => name).sort()
const withoutForms = (language: 'ru' | 'en') =>
  new Set([...texts[language].keys()].map((key) => key.replace(PLURAL, '')))

describe('переводы', () => {
  it('в обоих языках одни и те же тексты', () => {
    expect([...withoutForms('en')].sort()).toEqual([...withoutForms('ru')].sort())
  })

  it.each(LANGUAGES)('нет пустых строк: %s', (language) => {
    expect([...texts[language]].filter(([, text]) => !text.trim())).toEqual([])
  })

  it.each(LANGUAGES)('есть все формы множественного числа: %s', (language) => {
    const needed = new Intl.PluralRules(language).resolvedOptions().pluralCategories
    const plurals = new Set(
      [...texts[language].keys()].filter((key) => PLURAL.test(key)).map((key) => key.replace(PLURAL, '')),
    )
    expect(plurals.size).toBeGreaterThan(0)
    const missing = [...plurals].flatMap((key) =>
      needed.map((form) => `${key}_${form}`).filter((name) => !texts[language].has(name)),
    )
    expect(missing).toEqual([])
  })

  it('подстановки в переводе те же, что в оригинале', () => {
    const different = [...texts.en].filter(([key, text]) => {
      const original = texts.ru.get(key) ?? texts.ru.get(key.replace(PLURAL, '_other'))
      return original === undefined || placeholders(text).join() !== placeholders(original).join()
    })
    expect(different).toEqual([])
  })
})
