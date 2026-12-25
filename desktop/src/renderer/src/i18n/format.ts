import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'

const UNITS = ['byte', 'kilobyte', 'megabyte', 'gigabyte', 'terabyte'] as const

export function createFormat(language: string) {
  const number = (value: number, options?: Intl.NumberFormatOptions) =>
    new Intl.NumberFormat(language, options).format(value)

  return {
    number,

    /** Объём в тех же единицах, что у Проводника: 1 ГБ = 1024³ байт. */
    bytes(value: number): string {
      const power = value < 1 ? 0 : Math.min(Math.floor(Math.log2(value) / 10), UNITS.length - 1)
      const scaled = value / 1024 ** power
      return number(scaled, {
        style: 'unit',
        unit: UNITS[power],
        maximumFractionDigits: scaled < 10 ? 1 : 0,
      })
    },

    /** Общая длительность видео: до часа — в минутах, дальше — в часах. */
    duration(ms: number): string {
      const minutes = ms / 60_000
      return minutes < 60
        ? number(Math.round(minutes), { style: 'unit', unit: 'minute', unitDisplay: 'short' })
        : number(minutes / 60, {
            style: 'unit',
            unit: 'hour',
            unitDisplay: 'short',
            maximumFractionDigits: 1,
          })
    },

    date(iso: string): string {
      return new Intl.DateTimeFormat(language, { dateStyle: 'medium', timeStyle: 'short' }).format(
        new Date(iso),
      )
    },
  }
}

export type Format = ReturnType<typeof createFormat>

export function useFormat(): Format {
  const { i18n } = useTranslation()
  return useMemo(() => createFormat(i18n.language), [i18n.language])
}
