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

  it.each([
    [0, '0:00'],
    [59_999, '0:59'],
    [600_000, '10:00'],
    [3_600_000, '1:00:00'],
    [37_230_500, '10:20:30'],
  ])('время в записи %d', (ms, text) => {
    expect(ru.time(ms)).toBe(text)
  })

  it.each([
    [0, '5 с'],
    [21, '25 с'],
    [54, '55 с'],
    [55, '1 мин'],
    [840, '14 мин'],
    [3299, '55 мин'],
    [3300, '0,9 ч'],
    [9000, '2,5 ч'],
  ])('оценка ожидания %d с округляется', (seconds, text) => {
    expect(plain(ru.wait(seconds))).toBe(text)
  })
})
