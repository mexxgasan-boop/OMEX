import { create } from 'zustand'
import { api } from '../api/client'
import type { SectionName, Settings, SettingsPatch, SettingsView } from '../api/types'

interface SettingsStore {
  /** null — настройки ещё не получены. */
  view: SettingsView | null
  /** Сколько раз изменения сохранены: по нему окно показывает «Сохранено». */
  saves: number
  load: () => Promise<void>
  /** Бросает ApiError, если backend не принял значение; прежнее при этом сохраняется. */
  change: <S extends SectionName>(section: S, patch: SettingsPatch<S>) => Promise<void>
  reset: (section: SectionName) => Promise<void>
  /** Настройки изменились не из этого окна. */
  receive: (values: Settings) => void
}

export const useSettings = create<SettingsStore>((set) => ({
  view: null,
  saves: 0,
  load: async () => set({ view: await api((client) => client.GET('/api/settings')) }),
  change: async (section, patch) => {
    const view = await api((client) => client.PATCH('/api/settings', { body: { [section]: patch } }))
    set(({ saves }) => ({ view, saves: saves + 1 }))
  },
  reset: async (section) => {
    const view = await api((client) => client.POST('/api/settings/reset', { body: { section } }))
    set(({ saves }) => ({ view, saves: saves + 1 }))
  },
  receive: (values) => set(({ view }) => (view ? { view: { ...view, values } } : {})),
}))
