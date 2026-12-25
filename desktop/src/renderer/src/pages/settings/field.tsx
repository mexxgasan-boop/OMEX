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
  /** Получает id подписи, чтобы связать её с элементом управления. */
  children: (labelId: string) => ReactNode
}

/** Строка настройки: название и пояснение слева, управление справа. */
export function Field({ label, hint, error, onReset, children }: FieldProps) {
  const { t } = useTranslation()
  const id = useId()
  return (
    <div className="flex min-h-14 items-center gap-4 border-t border-line px-5 py-3">
      <div className="min-w-0 flex-1">
        <p id={id}>{label}</p>
        {hint && <p className="text-xs text-muted">{hint}</p>}
        {error && (
          <p role="alert" className="mt-0.5 text-xs text-critical">
            {error}
          </p>
        )}
      </div>
      {onReset && <IconButton icon={RotateCcw} label={t('settings.resetField')} onClick={onReset} />}
      {children(id)}
    </div>
  )
}
