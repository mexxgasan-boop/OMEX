import { AlertDialog } from 'radix-ui'
import type { ReactElement } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from './button'

export const DIALOG_OVERLAY = 'fixed inset-0 z-40 animate-fade bg-canvas/70'
export const DIALOG_FRAME =
  'fixed top-1/2 left-1/2 z-50 w-96 -translate-1/2 animate-fade rounded-xl border border-line-strong bg-panel p-5'

interface ConfirmProps {
  /** Кнопка, которая открывает вопрос. */
  children: ReactElement
  title: string
  text: string
  /** Подпись кнопки согласия: действие, а не «Да». */
  action: string
  danger?: boolean
  onConfirm: () => void
}

/** Вопрос перед действием, которое нельзя отменить. */
export function Confirm({ children, title, text, action, danger = false, onConfirm }: ConfirmProps) {
  const { t } = useTranslation()
  return (
    <AlertDialog.Root>
      <AlertDialog.Trigger asChild>{children}</AlertDialog.Trigger>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className={DIALOG_OVERLAY} />
        <AlertDialog.Content className={DIALOG_FRAME}>
          <AlertDialog.Title className="font-semibold break-words">{title}</AlertDialog.Title>
          <AlertDialog.Description className="mt-1 text-muted">{text}</AlertDialog.Description>
          <div className="mt-5 flex justify-end gap-2">
            <AlertDialog.Cancel asChild>
              <Button>{t('common.cancel')}</Button>
            </AlertDialog.Cancel>
            <AlertDialog.Action asChild>
              <Button variant={danger ? 'danger' : 'primary'} onClick={onConfirm}>
                {action}
              </Button>
            </AlertDialog.Action>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  )
}
