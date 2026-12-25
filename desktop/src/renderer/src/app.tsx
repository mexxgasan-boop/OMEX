import { useEffect } from 'react'
import { HashRouter, Navigate, Route, Routes } from 'react-router'
import { SECTIONS } from './features'
import { applyLanguage } from './i18n'
import { HomePage } from './pages/home/home-page'
import { PlannedPage } from './pages/planned-page'
import { SettingsPage } from './pages/settings/settings-page'
import { Sidebar } from './shell/sidebar'
import { useSettings } from './state/settings'
import { Toaster } from './ui/toaster'

export function App() {
  const language = useSettings(({ view }) => view?.values.interface.language)
  useEffect(() => {
    if (language) applyLanguage(language)
  }, [language])

  return (
    <HashRouter>
      <div className="flex h-full">
        <Sidebar />
        <main className="min-w-0 flex-1">
          <Routes>
            <Route path="/" element={<HomePage />} />
            {SECTIONS.map(
              ({ id, path, plannedFor }) =>
                id !== 'home' &&
                id !== 'settings' &&
                plannedFor && (
                  <Route key={id} path={path} element={<PlannedPage section={id} stage={plannedFor} />} />
                ),
            )}
            <Route path="/settings/:tab?" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
      <Toaster />
    </HashRouter>
  )
}
