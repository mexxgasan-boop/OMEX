/** Договор между главным процессом Electron и окном. Другого способа обратиться к системе у окна нет. */

export type FailureDetails = Record<string, string | number | boolean | null>

export interface BackendFailure {
  /**
   * Коды самого backend: bad_launch, data_dir_unavailable, database_*.
   * Коды Electron: not_installed (нет файлов), not_started (завершился сразу), timeout, crashed (падает снова и снова).
   */
  code: string
  message: string
  details: FailureDetails
}

export type BackendState =
  | { phase: 'stopped' }
  | { phase: 'starting' }
  | { phase: 'ready'; port: number; version: string }
  | { phase: 'restarting'; attempt: number }
  | { phase: 'failed'; failure: BackendFailure }

export const STORAGE_KEYS = [
  'projects_dir',
  'originals_dir',
  'clips_dir',
  'exports_dir',
  'images_dir',
  'models_dir',
] as const

export type StorageKey = (typeof STORAGE_KEYS)[number]

/** Папки открываются по имени: передать произвольный путь или программу из окна нельзя. */
export const FOLDER_TARGETS = ['logs', 'data', 'licenses', ...STORAGE_KEYS] as const

export type FolderTarget = (typeof FOLDER_TARGETS)[number]

export interface PickFolderOptions {
  title: string
  /** Папка, с которой откроется системный диалог. */
  current: string
}

export interface PickRecordingsOptions {
  title: string
  multiple: boolean
  /** Подписи в списке типов файлов. */
  filters: { video: string; all: string }
  /** Файл или папка, с которых откроется диалог. */
  current?: string
}

export type RendererLogLevel = 'warn' | 'error'

export interface MexeditBridge {
  backend: {
    getState(): Promise<BackendState>
    /** Возвращает функцию отписки. */
    onState(listener: (state: BackendState) => void): () => void
    restart(): Promise<void>
  }
  /** Системный диалог выбора папки; null — пользователь передумал. */
  pickFolder(options: PickFolderOptions): Promise<string | null>
  /** false — папки нет или система не смогла её открыть. */
  openFolder(target: FolderTarget): Promise<boolean>
  /** Системный диалог выбора видеофайлов; пустой список — пользователь передумал. */
  pickRecordings(options: PickRecordingsOptions): Promise<string[]>
  /** Путь файла, который перетащили в окно. */
  pathOf(file: File): string
  /** Показывает запись проекта в Проводнике; false — файла нет на месте. */
  showRecording(projectId: number): Promise<boolean>
  log(level: RendererLogLevel, message: string): void
}

/** Имена каналов IPC. */
export const CHANNELS = {
  backendState: 'backend:state',
  backendStateChanged: 'backend:state-changed',
  backendRestart: 'backend:restart',
  pickFolder: 'folder:pick',
  openFolder: 'folder:open',
  pickRecordings: 'recording:pick',
  showRecording: 'recording:show',
  log: 'log',
} as const
