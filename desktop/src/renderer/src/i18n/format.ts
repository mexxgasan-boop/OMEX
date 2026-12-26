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

    /** Время внутри записи: 1:02:03 или 2:03. */
    time(ms: number): string {
      const total = Math.floor(ms / 1000)
      const [hours, minutes, seconds] = [Math.floor(total / 3600), Math.floor(total / 60) % 60, total % 60]
      const two = (value: number) => String(value).padStart(2, '0')
      return hours ? `${hours}:${two(minutes)}:${two(seconds)}` : `${minutes}:${two(seconds)}`
    },

    /** Сколько ещё ждать. Оценка приблизительная, поэтому и число округляется. */
    wait(seconds: number): string {
      const unit = seconds < 55 ? 'second' : seconds < 3300 ? 'minute' : 'hour'
      const rounded = {
        second: Math.max(5, Math.ceil(seconds / 5) * 5),
        minute: Math.round(seconds / 60),
        hour: Math.round(seconds / 360) / 10,
      }[unit]
      return number(rounded, { style: 'unit', unit, unitDisplay: 'short' })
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
