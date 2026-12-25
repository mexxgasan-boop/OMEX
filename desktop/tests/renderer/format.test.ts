import { describe, expect, it } from 'vitest'
import { createFormat } from '../../src/renderer/src/i18n/format'

/** Intl разделяет число и единицу неразрывным пробелом: для сравнения важен только сам текст. */
const plain = (text: string) => text.replace(/\s/g, ' ')

describe('формат чисел', () => {
  const ru = createFormat('ru')
  const en = createFormat('en')

  it.each([
    [0, '0 Б'],
    [1023, '1 023 Б'],
    [1536, '1,5 кБ'],
    [57 * 1024 ** 3, '57 ГБ'],
    [1.5 * 1024 ** 4, '1,5 ТБ'],
    [5000 * 1024 ** 4, '5 000 ТБ'],
  ])('объём %d', (bytes, text) => {
    expect(plain(ru.bytes(bytes)).toLowerCase()).toBe(text.toLowerCase())
  })

  it('длительность: до часа в минутах, дальше в часах', () => {
    expect(plain(ru.duration(0))).toBe('0 мин')
    expect(plain(ru.duration(59 * 60_000))).toBe('59 мин')
    expect(plain(ru.duration(90 * 60_000))).toBe('1,5 ч')
    expect(plain(en.duration(90 * 60_000))).toBe('1.5 hr')
  })
})
