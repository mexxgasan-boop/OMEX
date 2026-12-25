import { create } from 'zustand'

export interface Toast {
  id: number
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

/** Сообщает о неудаче действия, у которого на странице нет своего места для ошибки. */
export function showProblem(text: string): void {
  useToasts.setState(({ items }) => ({ items: [...items.slice(-2), { id: ++lastId, text }] }))
}
