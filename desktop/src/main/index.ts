import { mkdirSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { setTimeout as sleep } from 'node:timers/promises'
import { app, crashReporter, dialog, Menu, nativeTheme, session, type BrowserWindow } from 'electron'
import { CHANNELS } from '../shared/bridge'
import { APP_ORIGIN, registerAppScheme, serveApp } from './app-protocol'
import { locateBackend } from './backend/runtime'
import { BackendSupervisor } from './backend/supervisor'
import { registerIpc } from './ipc'
import { createLogger, type Logger } from './logger'
import { resolveDirectories, type Directories } from './paths'
import { isolateChromium, SessionGuard } from './session-guard'
import { createMainWindow } from './window'

/** Больше ждать остановки backend при выходе нет смысла: он закроется сам, когда исчезнет канал. */
const QUIT_LIMIT_MS = 10_000

const devServer = app.isPackaged ? null : (process.env.ELECTRON_RENDERER_URL ?? null)

const directories = resolveDirectories({
  platform: process.platform,
  packaged: app.isPackaged,
  env: process.env,
  home: app.getPath('home'),
  appData: app.getPath('appData'),
})
const log = createLogger({ file: join(directories.logs, 'desktop.log'), echo: !app.isPackaged })

process.on('uncaughtException', (error) => log.error('Необработанное исключение:', error))
process.on('unhandledRejection', (reason) => log.error('Необработанный отказ:', reason))

try {
  mkdirSync(directories.shell, { recursive: true })
  // До проверки второго экземпляра: признак запущенного приложения хранится в этой папке.
  app.setPath('userData', directories.shell)
  app.setAppUserModelId('app.mexedit.desktop')
  registerAppScheme()
  isolateChromium()
  if (app.requestSingleInstanceLock()) {
    // Отчёты о сбоях остаются на компьютере и нужны только для диагностики.
    crashReporter.start({ uploadToServer: false })
    run(directories, log).catch(giveUp)
  } else {
    app.quit()
  }
} catch (error) {
  giveUp(error)
}

/** Окна ещё нет, поэтому о проблеме сообщает система. */
function giveUp(error: unknown): void {
  log.error('Приложение не запустилось:', error)
  dialog.showErrorBox('MEXEDIT', `Приложение не запустилось.\n\n${String(error)}\n\n${directories.logs}`)
  app.exit(1)
}

async function run(directories: Directories, log: Logger): Promise<void> {
  log.info(`MEXEDIT ${app.getVersion()}, Electron ${process.versions.electron}, ${process.platform}`)
  let window: BrowserWindow | null = null

  await app.whenReady()
  nativeTheme.themeSource = 'dark'
  Menu.setApplicationMenu(null)

  const origin = devServer ? new URL(devServer).origin : APP_ORIGIN
  serveApp(join(import.meta.dirname, '../renderer'))
  const guard = new SessionGuard(session.defaultSession, log.scope('network'), devServer)

  const resources = app.isPackaged ? process.resourcesPath : resolve(app.getAppPath(), '../build/runtime')
  const supervisor = new BackendSupervisor({
    command: locateBackend({
      platform: process.platform,
      packaged: app.isPackaged,
      resources,
      repository: resolve(app.getAppPath(), '..'),
    }),
    parameters: { data_dir: directories.data, videos_dir: directories.videos, allowed_origins: [origin] },
    log: log.scope('backend'),
  })
  supervisor.on('state', (state) => {
    guard.connect(supervisor.connection)
    window?.webContents.send(CHANNELS.backendStateChanged, state)
  })
  supervisor.start()

  registerIpc({
    supervisor,
    folders: { logs: directories.logs, data: directories.data, licenses: join(resources, 'licenses') },
    origin,
    window: () => window,
    log,
  })

  window = createMainWindow({
    url: devServer ?? `${APP_ORIGIN}/index.html`,
    stateFile: join(directories.shell, 'window.json'),
    devTools: !app.isPackaged,
    log: log.scope('window'),
  })
  window.on('closed', () => (window = null))

  app.on('second-instance', () => {
    if (window?.isMinimized()) window.restore()
    // Не focus: окно могло и не появиться, если сбоит видеодрайвер.
    window?.show()
  })
  app.on('child-process-gone', (_event, { type, reason, exitCode }) => {
    if (reason !== 'clean-exit') log.error(`Завершился процесс ${type}: ${reason}, код ${exitCode}`)
  })
  app.on('window-all-closed', () => app.quit())

  let stopped = false
  // Здесь окна уже нет, а вместе с ним закрылись и его соединения: backend не ждёт, пока видео досмотрят.
  app.on('will-quit', (event) => {
    if (stopped) return
    event.preventDefault()
    void Promise.race([supervisor.stop(), sleep(QUIT_LIMIT_MS)]).finally(() => {
      stopped = true
      log.info('Приложение закрыто')
      app.quit()
    })
  })
}
