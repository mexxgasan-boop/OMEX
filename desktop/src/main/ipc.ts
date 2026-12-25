import { stat } from 'node:fs/promises'
import {
  dialog,
  ipcMain,
  shell,
  type BrowserWindow,
  type IpcMainEvent,
  type IpcMainInvokeEvent,
} from 'electron'
import {
  CHANNELS,
  FOLDER_TARGETS,
  type FolderTarget,
  type PickFolderOptions,
  type StorageKey,
} from '../shared/bridge'
import type { BackendSupervisor } from './backend/supervisor'
import type { Logger } from './logger'

interface Options {
  supervisor: BackendSupervisor
  folders: Record<Exclude<FolderTarget, StorageKey>, string>
  /** Источник, которому разрешено обращаться к главному процессу. */
  origin: string
  window: () => BrowserWindow | null
  log: Logger
}

const MAX_LOG_LENGTH = 8_000

export function registerIpc({ supervisor, folders, origin, window, log: root }: Options): void {
  const log = root.scope('ipc')
  const pageLog = root.scope('page')

  function isTrusted({ sender, senderFrame }: IpcMainEvent | IpcMainInvokeEvent): boolean {
    const trusted =
      sender === window()?.webContents && senderFrame === sender.mainFrame && senderFrame.origin === origin
    if (!trusted) log.warn(`Отклонён вызов IPC от ${senderFrame?.origin ?? 'неизвестного источника'}`)
    return trusted
  }

  function handle(channel: string, handler: (argument: unknown) => unknown): void {
    ipcMain.handle(channel, (event, argument: unknown) => {
      if (!isTrusted(event)) throw new Error('Доступ запрещён')
      return handler(argument)
    })
  }

  handle(CHANNELS.backendState, () => supervisor.state)
  handle(CHANNELS.backendRestart, () => supervisor.restart())

  handle(CHANNELS.pickFolder, async (options) => {
    const parent = window()
    const { title, current } = options as PickFolderOptions
    if (!parent) return null
    const { canceled, filePaths } = await dialog.showOpenDialog(parent, {
      title,
      defaultPath: current,
      properties: ['openDirectory', 'createDirectory', 'dontAddToRecent'],
    })
    return canceled ? null : (filePaths[0] ?? null)
  })

  handle(CHANNELS.openFolder, async (target) => {
    if (!FOLDER_TARGETS.includes(target as FolderTarget)) throw new Error('Неизвестная папка')
    const path = await resolveFolder(target as FolderTarget)
    // Проверка обязательна: openPath запустил бы программу, окажись она по этому пути.
    if (!path || !(await isFolder(path))) {
      log.warn(`Папка ${String(target)} недоступна: ${path ?? 'путь неизвестен'}`)
      return false
    }
    const problem = await shell.openPath(path)
    if (problem) log.warn(`Не удалось открыть ${path}: ${problem}`)
    return !problem
  })

  ipcMain.on(CHANNELS.log, (event, level: unknown, message: unknown) => {
    if (!isTrusted(event)) return
    pageLog[level === 'error' ? 'error' : 'warn'](String(message).slice(0, MAX_LOG_LENGTH))
  })

  /** Путь пользовательской папки узнаётся у backend, а не у окна. */
  async function resolveFolder(target: FolderTarget): Promise<string | null> {
    if (target in folders) return folders[target as keyof typeof folders]
    const { connection } = supervisor
    if (!connection) return null
    try {
      const response = await fetch(`http://127.0.0.1:${connection.port}/api/settings`, {
        headers: { Authorization: `Bearer ${connection.token}` },
        signal: AbortSignal.timeout(5_000),
      })
      const { values } = (await response.json()) as { values: { storage: Record<StorageKey, string> } }
      return values.storage[target as StorageKey]
    } catch (error) {
      log.warn('Настройки папок не получены:', error)
      return null
    }
  }
}

async function isFolder(path: string): Promise<boolean> {
  try {
    return (await stat(path)).isDirectory()
  } catch {
    return false
  }
}
