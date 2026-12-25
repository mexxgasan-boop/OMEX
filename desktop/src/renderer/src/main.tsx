import '@fontsource-variable/inter/wght.css'
import './styles.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './app'
import { startI18n } from './i18n'
import { ErrorBoundary } from './shell/error-boundary'
import { followBackend } from './state/backend'

const { mexedit } = window

window.addEventListener('error', ({ error, message }) => {
  mexedit.log('error', error instanceof Error ? (error.stack ?? message) : message)
})
window.addEventListener('unhandledrejection', ({ reason }) => {
  mexedit.log('error', reason instanceof Error ? (reason.stack ?? reason.message) : String(reason))
})
// Файл, брошенный мимо, браузер попытался бы открыть вместо приложения. Приём файлов — этап 2.
for (const event of ['dragover', 'drop']) {
  window.addEventListener(event, (drag) => drag.preventDefault())
}

const root = document.getElementById('root')
if (!root) throw new Error('В index.html нет элемента root')

await startI18n()
followBackend(mexedit)
createRoot(root).render(
  <StrictMode>
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  </StrictMode>,
)
