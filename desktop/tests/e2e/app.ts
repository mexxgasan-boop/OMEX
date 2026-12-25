import { mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { setTimeout as sleep } from 'node:timers/promises'
import { _electron, expect, test as base, type ElectronApplication, type Page } from '@playwright/test'

/** Папки одного теста. В имени — всё, на чём обычно ломаются пути. */
export interface Workspace {
  root: string
  data: string
  videos: string
}

export class MexeditApp {
  readonly electron: ElectronApplication
  readonly page: Page

  constructor(electron: ElectronApplication, page: Page) {
    this.electron = electron
    this.page = page
  }

  get status() {
    return this.page.getByTestId('backend-status')
  }

  async ready(): Promise<this> {
    await expect(this.status).toHaveText(/работает|running/)
    return this
  }

  async open(section: string, tab?: string): Promise<void> {
    await this.page.getByRole('complementary').getByRole('link', { name: section }).click()
    if (tab) await this.page.getByRole('main').getByRole('link', { name: tab, exact: true }).click()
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

// Chromium отказывается работать в песочнице от имени root: так бывает только в контейнере.
export const LAUNCH_ARGS = process.getuid?.() === 0 ? ['.', '--no-sandbox'] : ['.']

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
    await use({ root, data: join(root, 'Данные 100% #1'), videos: join(root, 'Видео & клипы') })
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
    if (info.status !== info.expectedStatus) {
      for (const name of ['desktop.log', 'backend.log', 'errors.log']) {
        const body = await readFile(join(workspace.data, 'logs', name)).catch(() => null)
        if (body) await info.attach(name, { body, contentType: 'text/plain' })
      }
    }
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
