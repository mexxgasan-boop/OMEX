import { mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { setTimeout as sleep } from 'node:timers/promises'
import { _electron, expect, test as base, type ElectronApplication, type Page } from '@playwright/test'
import { AppWindow } from '../support/app-window'

/** Папки одного теста. В имени — всё, на чём обычно ломаются пути. */
export interface Workspace {
  root: string
  data: string
  videos: string
  /** Что должно оказаться в журнале ошибок backend. После обычной работы он пуст. */
  errors: RegExp
}

export class MexeditApp extends AppWindow {
  readonly electron: ElectronApplication

  constructor(electron: ElectronApplication, page: Page) {
    super(page)
    this.electron = electron
  }

  /** Отвечает вместо системного диалога, которым из теста управлять нельзя. Без путей — «Отмена». */
  answerDialog(...paths: string[]): Promise<void> {
    return this.electron.evaluate(({ dialog }, chosen) => {
      dialog.showOpenDialog = () => Promise.resolve({ canceled: chosen.length === 0, filePaths: chosen })
    }, paths)
  }

  /** Закрывает окно, как это делает пользователь, и ждёт завершения приложения. */
  async close(): Promise<void> {
    const exited = this.electron.waitForEvent('close')
    await this.electron.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0]?.close())
    await exited
  }
}

interface Fixtures {
  workspace: Workspace
  launch: () => Promise<MexeditApp>
}

// От имени root приложение запускают только в контейнере. Песочница Chromium там не работает, а видеокарты нет:
// её поиск кончается сбоем видеопроцесса, после которого запущенное из Playwright окно иногда остаётся пустым.
export const LAUNCH_ARGS = process.getuid?.() === 0 ? ['.', '--no-sandbox', '--disable-gpu'] : ['.']

export const environment = ({ data, videos }: Workspace) => ({
  ...(process.env as Record<string, string>),
  // В контейнере без UTF-8 Chromium по нескольку секунд ждёт файлы с русскими именами. Windows это не касается.
  LC_ALL: 'C.UTF-8',
  MEXEDIT_DATA_DIR: data,
  MEXEDIT_VIDEOS_DIR: videos,
})

export const test = base.extend<Fixtures>({
  workspace: async ({}, use) => {
    const root = await mkdtemp(join(tmpdir(), 'mexedit '))
    await use({
      root,
      data: join(root, 'Данные 100% #1'),
      videos: join(root, 'Видео & клипы'),
      errors: /^$/,
    })
    // Windows отпускает файлы завершённого процесса не сразу.
    await rm(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 })
  },

  launch: async ({ workspace }, use, info) => {
    const running: ElectronApplication[] = []
    await use(async () => {
      const electron = await _electron.launch({ args: LAUNCH_ARGS, env: environment(workspace) })
      running.push(electron)
      electron.once('close', () => running.splice(running.indexOf(electron), 1))
      return new MexeditApp(electron, await electron.firstWindow())
    })
    for (const electron of [...running]) await electron.close()
    const journal = (name: string) => readFile(join(workspace.data, 'logs', name), 'utf8').catch(() => '')
    if (info.status !== info.expectedStatus) {
      // Не вложением: от него в выводе остаётся только начало.
      for (const name of ['desktop.log', 'backend.log', 'errors.log']) {
        const body = await journal(name)
        if (body) console.log(`${name}, ${info.title}:\n${body}`)
      }
    }
    expect(await journal('errors.log'), 'журнал ошибок').toMatch(workspace.errors)
  },
})

export { expect }

/** Номер процесса backend. Берётся из журнала: в Windows запускающий python.exe и сам backend — разные процессы. */
export async function backendPid({ data }: Workspace): Promise<number> {
  const log = await readFile(join(data, 'logs', 'backend.log'), 'utf8')
  const pid = [...log.matchAll(/PID (\d+)/g)].at(-1)?.[1]
  if (!pid) throw new Error('В журнале нет номера процесса')
  return Number(pid)
}

export function isRunning(pid: number): boolean {
  try {
    process.kill(pid, 0)
    return true
  } catch {
    return false
  }
}

export async function waitForExit(pid: number, timeoutMs = 10_000): Promise<void> {
  const deadline = performance.now() + timeoutMs
  while (isRunning(pid)) {
    if (performance.now() > deadline) throw new Error(`Процесс ${pid} не завершился за ${timeoutMs} мс`)
    await sleep(100)
  }
}
