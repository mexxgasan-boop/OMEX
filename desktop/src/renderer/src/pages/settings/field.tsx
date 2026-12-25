import { clsx } from 'clsx'
import { RotateCcw } from 'lucide-react'
import { useId, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { IconButton } from '../../ui/button'

interface FieldProps {
  label: string
  hint?: string | undefined
  /** Почему последнее значение не принято. */
  error?: string | null
  /** Есть, только если значение отличается от стандартного. */
  onReset?: (() => void) | undefined
  /** Управление широкое: когда места мало, оно переходит под название. */
  wide?: boolean
  /** Получает id подписи, чтобы связать её с элементом управления. */
  children: (labelId: string) => ReactNode
}

/** Строка настройки: название и пояснение слева, управление справа. */
export function Field({ label, hint, error, onReset, wide = false, children }: FieldProps) {
  const { t } = useTranslation()
  const id = useId()
  return (
    <div
      className={clsx(
        'flex min-h-14 items-center gap-x-4 gap-y-3 border-t border-line px-5 py-3',
        wide && 'flex-wrap',
      )}
    >
      <div className={clsx('min-w-0 flex-1', wide && 'basis-72')}>
        <p id={id}>{label}</p>
        {hint && <p className="text-xs wrap-anywhere text-muted">{hint}</p>}
        {error && (
          <p role="alert" className="mt-0.5 text-xs wrap-anywhere text-critical">
            {error}
          </p>
        )}
      </div>
      {onReset && <IconButton icon={RotateCcw} label={t('settings.resetField')} onClick={onReset} />}
      {children(id)}
    </div>
  )
}
