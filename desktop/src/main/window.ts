import { join } from 'node:path'
import { BrowserWindow, screen } from 'electron'
import type { Logger } from './logger'
import { fitToScreens, loadWindowState, MIN_HEIGHT, MIN_WIDTH, saveWindowState } from './window-state'

/** Совпадают с цветами styles.css: иначе при запуске окно мигнёт другим цветом. */
const BACKGROUND = '#0b0b0e'
const TITLE_BAR = { color: BACKGROUND, symbolColor: '#a4a4b2', height: 47 }

interface Options {
  /** Адрес страницы: app:// или сервер разработки. */
  url: string
  stateFile: string
  devTools: boolean
  log: Logger
}

export function createMainWindow({ url, stateFile, devTools, log }: Options): BrowserWindow {
  const state = fitToScreens(
    loadWindowState(stateFile),
    screen.getAllDisplays().map((display) => display.workArea),
    screen.getPrimaryDisplay().workArea,
  )
  const { maximized, ...bounds } = state
  const window = new BrowserWindow({
    ...bounds,
    minWidth: MIN_WIDTH,
    minHeight: MIN_HEIGHT,
    show: false,
    title: 'MEXEDIT',
    backgroundColor: BACKGROUND,
    titleBarStyle: 'hidden',
    titleBarOverlay: TITLE_BAR,
    webPreferences: {
      preload: join(import.meta.dirname, '../preload/index.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      spellcheck: false,
      devTools,
    },
  })
  const { webContents } = window

  window.once('ready-to-show', () => {
    if (maximized) window.maximize()
    window.show()
    log.info('Окно показано')
  })
  window.on('close', () => {
    try {
      saveWindowState(stateFile, { ...window.getNormalBounds(), maximized: window.isMaximized() })
    } catch (error) {
      log.warn('Положение окна не сохранено:', error)
    }
  })

  // Окно показывает только само приложение: ссылка или брошенный мимо файл не должны его увести.
  webContents.on('will-navigate', (event) => {
    if (!isSameSite(event.url, url)) event.preventDefault()
  })
  webContents.on('will-attach-webview', (event) => event.preventDefault())
  webContents.setWindowOpenHandler(() => ({ action: 'deny' }))

  webContents.on('did-fail-load', (_event, code, description, failedUrl) => {
    log.error(`Страница не загрузилась: ${failedUrl}: ${description} (${code})`)
  })
  webContents.on('preload-error', (_event, path, error) => log.error(`Сбой preload ${path}:`, error))
  webContents.on('unresponsive', () => log.warn('Окно не отвечает'))
  if (devTools) {
    webContents.on('before-input-event', (_event, { type, key }) => {
      if (type === 'keyDown' && key === 'F12') webContents.toggleDevTools()
    })
  }

  let lastCrash = -Infinity
  webContents.on('render-process-gone', (_event, { reason, exitCode }) => {
    if (reason === 'clean-exit') return
    log.error(`Процесс окна завершился: ${reason}, код ${exitCode}`)
    // Повторный сбой сразу после перезагрузки означал бы бесконечный цикл.
    const now = performance.now()
    if (now - lastCrash > 10_000) webContents.reload()
    lastCrash = now
  })

  void window.loadURL(url)
  return window
}

/** Свойство origin не подходит: для схем app: и file: оно одинаково равно "null". */
function isSameSite(first: string, second: string): boolean {
  const [a, b] = [new URL(first), new URL(second)]
  return a.protocol === b.protocol && a.host === b.host
}
