import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import type { Settings } from '../api/types'
import { en } from './en'
import { ru } from './ru'

export type Language = Settings['interface']['language']

/** Язык нужен раньше, чем ответит backend: например, чтобы сообщить, что он не запустился. */
const STORAGE_KEY = 'language'

export async function startI18n(): Promise<void> {
  const saved = localStorage.getItem(STORAGE_KEY)
  await i18n.use(initReactI18next).init({
    resources: { ru: { translation: ru }, en: { translation: en } },
    lng: saved === 'en' ? 'en' : 'ru',
    fallbackLng: 'ru',
    interpolation: { escapeValue: false },
  })
  document.documentElement.lang = i18n.language
}

export function applyLanguage(language: Language): void {
  if (i18n.language === language) return
  localStorage.setItem(STORAGE_KEY, language)
  document.documentElement.lang = language
  void i18n.changeLanguage(language)
}
