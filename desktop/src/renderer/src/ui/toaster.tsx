import { X } from 'lucide-react'
import { Toast } from 'radix-ui'
import { useTranslation } from 'react-i18next'
import { useToasts } from '../state/toasts'
import { IconButton } from './button'
import { StateIcon } from './state-icon'

export function Toaster() {
  const { t } = useTranslation()
  const { items, dismiss } = useToasts()
  return (
    <Toast.Provider duration={8000} label={t('common.notification')}>
      {items.map(({ id, level, text }) => (
        <Toast.Root
          key={id}
          onOpenChange={(open) => !open && dismiss(id)}
          className="flex w-96 animate-fade items-start gap-3 rounded-lg border border-line-strong bg-raised p-3 shadow-xl shadow-canvas"
        >
          <StateIcon level={level} label={t(`checks.state.${level}`)} className="mt-0.5" />
          <Toast.Description className="min-w-0 flex-1 break-words">{text}</Toast.Description>
          <Toast.Close asChild>
            <IconButton icon={X} label={t('common.close')} className="-mt-1 -mr-1" />
          </Toast.Close>
        </Toast.Root>
      ))}
      <Toast.Viewport
        label={t('common.notifications')}
        className="fixed right-4 bottom-4 z-50 flex flex-col gap-2 outline-none"
      />
    </Toast.Provider>
  )
}
