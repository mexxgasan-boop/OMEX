import { createContext, useContext, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError } from '../../api/client'
import type { SectionName, Settings, SettingsPatch, SettingsView } from '../../api/types'
import { describeError } from '../../i18n/errors'
import { useSettings } from '../../state/settings'

/** Настройки, которые уже загружены: раздел показывается только вместе с ними. */
export const SettingsContext = createContext<SettingsView | null>(null)

export function useSettingsView(): SettingsView {
  const view = useContext(SettingsContext)
  if (!view) throw new Error('Раздел настроек показан до их загрузки')
  return view
}

interface Setting<T> {
  value: T
  error: string | null
  /** Никогда не завершается ошибкой: причина отказа попадает в error. */
  save: (next: T) => Promise<void>
  onReset: (() => void) | undefined
}

/** Одно значение настроек: текущее, сохранение, возврат к стандартному. */
export function useSetting<S extends SectionName, K extends keyof Settings[S]>(
  section: S,
  name: K,
): Setting<Settings[S][K]> {
  const { values, defaults } = useSettingsView()
  const { error, attempt } = useAttempt()
  const value = values[section][name]
  const standard = defaults[section][name]
  const save = (next: Settings[S][K]) =>
    attempt(() => useSettings.getState().change(section, { [name]: next } as unknown as SettingsPatch<S>))
  return { value, error, save, onReset: value === standard ? undefined : () => void save(standard) }
}

/** Выполняет изменение и запоминает понятную причину отказа. */
export function useAttempt() {
  const { t } = useTranslation()
  const [failure, setFailure] = useState<ApiError | null>(null)

  async function attempt(change: () => Promise<void>): Promise<void> {
    try {
      await change()
      setFailure(null)
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      setFailure(error)
    }
  }

  return { error: failure && describeError(t, failure), attempt }
}
