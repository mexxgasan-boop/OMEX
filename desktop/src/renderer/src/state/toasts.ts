import { create } from 'zustand'
import type { StateLevel } from '../ui/state-icon'

export interface Toast {
  id: number
  level: StateLevel
  text: string
}

interface ToastStore {
  items: Toast[]
  dismiss: (id: number) => void
}

let lastId = 0

export const useToasts = create<ToastStore>((set) => ({
  items: [],
  dismiss: (id) => set(({ items }) => ({ items: items.filter((item) => item.id !== id) })),
}))

function show(level: StateLevel, text: string): void {
  useToasts.setState(({ items }) => ({ items: [...items.slice(-2), { id: ++lastId, level, text }] }))
}

/** Сообщает о неудаче действия, у которого на странице нет своего места для ошибки. */
export const showProblem = (text: string) => show('error', text)

/** Сообщает об итоге, который иначе остался бы незамеченным. */
export const showNotice = (text: string) => show('ok', text)
