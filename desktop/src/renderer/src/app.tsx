import { useEffect } from 'react'
import { HashRouter, Navigate, Route, Routes } from 'react-router'
import { SECTIONS } from './features'
import { applyLanguage } from './i18n'
import { HistoryPage } from './pages/history/history-page'
import { HomePage } from './pages/home/home-page'
import { PlannedPage } from './pages/planned-page'
import { ProjectPage } from './pages/project/project-page'
import { SettingsPage } from './pages/settings/settings-page'
import { UploadPage } from './pages/upload/upload-page'
import { FileDrop } from './shell/file-drop'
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
            <Route path="/upload" element={<UploadPage />} />
            <Route path="/history" element={<HistoryPage />} />
            <Route path="/history/:projectId" element={<ProjectPage />} />
            <Route path="/settings/:tab?" element={<SettingsPage />} />
            {SECTIONS.map(
              ({ id, path, plannedFor }) =>
                plannedFor && (
                  <Route key={id} path={path} element={<PlannedPage section={id} stage={plannedFor} />} />
                ),
            )}
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </main>
      </div>
      <FileDrop />
      <Toaster />
    </HashRouter>
  )
}
