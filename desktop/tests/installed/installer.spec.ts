import { execFileSync, spawn } from 'node:child_process'
import { once } from 'node:events'
import { existsSync, readFileSync, statSync } from 'node:fs'
import { mkdir, open, readdir, readFile, rm, stat, writeFile } from 'node:fs/promises'
import { dirname, join, relative, resolve } from 'node:path'
import { setTimeout as sleep } from 'node:timers/promises'
import { chromium, expect, test, type Browser } from '@playwright/test'
import { AppWindow } from '../support/app-window'
import { CODECS, makeRecording } from '../support/recordings'
import {
  knownFolder,
  modulesOf,
  moveVideosFolder,
  processesIn,
  quoted,
  run,
  shortcutTargets,
  uninstallEntries,
  Wizard,
} from './windows'

// Проверки ставят и удаляют приложение вместе с данными, поэтому на чьём-то компьютере им не место.
test.skip(
  process.platform !== 'win32' || !process.env.GITHUB_ACTIONS,
  'Только на одноразовой машине GitHub Actions',
)
// Это одна история от установки до удаления.
test.describe.configure({ mode: 'serial' })

const BUILD = resolve('../build')
const { version: VERSION } = JSON.parse(readFileSync('package.json', 'utf8')) as { version: string }
/** Второй установщик собирается только для проверки обновления (.github/workflows/windows.yml). */
const NEXT_VERSION = '99.0.0'
const SETUP = join(BUILD, 'installer', `MEXEDIT-Setup-${VERSION}.exe`)
const NEXT_SETUP = join(BUILD, 'installer-next', `MEXEDIT-Setup-${NEXT_VERSION}.exe`)
const PACKED = join(BUILD, 'installer', 'win-unpacked')

const FOLDER = 'C:\\Мои программы\\MEXEDIT'
const UNINSTALLER = 'Uninstall MEXEDIT.exe'
const CLIP = join('Мои клипы', 'clip.mp4')
const RECORDINGS = 'C:\\Записи стримов'
const [DIRECT, CONVERTED] = ['Стрим 25 декабря', 'Стрим 26 декабря'] as const
const DEBUG_PORT = 9333
/** Windows и её антивирус, который подгружает себя в чужие процессы. */
const SYSTEM = ['c:\\windows\\', 'c:\\programdata\\microsoft\\windows defender\\']

let data: string
let videos: string

test.beforeAll(() => {
  data = join(knownFolder('LocalApplicationData'), 'MEXEDIT')
  videos = join(knownFolder('MyVideos'), 'MEXEDIT')
})

test.afterEach(async ({}, info) => {
  if (info.status === info.expectedStatus) return
  await photo('failure')
  for (const name of ['desktop.log', 'backend.log', 'errors.log']) {
    const body = await readFile(join(data, 'logs', name)).catch(() => null)
    if (body) await info.attach(name, { body, contentType: 'text/plain' })
  }
})

test('тихая установка в папку с пробелом и русскими буквами', async () => {
  const started = performance.now()
  expect(await run(SETUP, `/S /currentuser /D=${FOLDER}`)).toBe(0)
  measure('Установка', started)
  console.log(`Установщик: ${megabytes(SETUP)} МБ`)

  const installed = await filesIn(FOLDER)
  expect(installed.delete(UNINSTALLER)).toBe(true)
  expect(installed).toEqual(await filesIn(PACKED))

  expect(uninstallEntries()).toEqual([
    expect.objectContaining({
      Hive: 'HKCU',
      DisplayName: 'MEXEDIT',
      DisplayVersion: VERSION,
      Publisher: 'MEXEDIT',
    }),
  ])
  expect(shortcutTargets()).toEqual([join(FOLDER, 'MEXEDIT.exe'), join(FOLDER, 'MEXEDIT.exe')])
  expect(existsSync(join(data, '..', 'mexedit-updater')), 'лишняя копия установщика').toBe(false)
})

test('первый запуск: работает со своими Python и FFmpeg', async () => {
  const app = await start()
  const { page } = app
  const checks = page.getByRole('region', { name: 'Проверка компьютера' })
  await expect(checks.getByText('Версия n8.1.3-1018-g945159fc5b')).toBeVisible()
  expect((await readdir(videos)).sort()).toEqual(['Clips', 'Exports', 'Images', 'Originals', 'Projects'])

  const processes = processesIn(FOLDER)
  expect(processes.map(({ Name }) => Name)).toContain('python.exe')
  for (const { ProcessId, Name } of processes) {
    const modules = modulesOf(ProcessId).map((path) => path.toLowerCase())
    const own = (path: string) => path.startsWith(`${FOLDER.toLowerCase()}\\`)
    const outside = modules.filter((path) => !own(path) && !SYSTEM.some((folder) => path.startsWith(folder)))
    expect(outside, `${Name}: библиотеки не из поставки и не из Windows`).toEqual([])
    // На чистом компьютере этих библиотек в папке Windows нет. Похожая msvcp_win.dll — часть самой системы.
    const runtime = modules.filter((path) => /\\(python|vcruntime|msvcp|concrt)\d[^\\]*$/.test(path))
    expect(
      runtime.filter((path) => !own(path)),
      `${Name}: библиотеки Visual C++`,
    ).toEqual([])
  }

  await photo('home')
  await app.open('Настройки', 'Сохранение')
  await expect(page.getByText(join(videos, 'Exports'))).toBeVisible()
  await photo('settings')

  await app.open('Настройки', 'Интерфейс')
  await page.getByRole('radio', { name: 'English' }).click()
  await expect(page.getByRole('link', { name: 'Settings' })).toBeVisible()
  await close()
  expect(await lastLogLine()).toContain('Приложение закрыто')
})

test('записи добавляются перетаскиванием и воспроизводятся', async () => {
  await mkdir(RECORDINGS)
  const files = [join(RECORDINGS, `${DIRECT}.mp4`), join(RECORDINGS, `${CONVERTED}.avi`)] as const
  await makeRecording(files[0])
  // Такой файл окно открыть не может: копию для просмотра готовит FFmpeg.
  await makeRecording(files[1], CODECS.mpeg4)

  const app = await start()
  const drop = await app.drag([...files])
  await drop()
  await expect(app.main.getByText('No damage found')).toHaveCount(files.length)
  await photo('upload')
  for (const name of [DIRECT, CONVERTED]) {
    await app.openProject(name, 'Project history')
    await app.showsFrame('красный')
    await app.seek(0.5)
    await app.showsFrame('зелёный')
  }
  await photo('project')
  // Просмотр открыт, и это не должно ни задержать выход, ни попасть в журнал ошибок.
  await close()
})

test('папка «Видео» на отключённом диске: приложение работает и сообщает об этом', async () => {
  moveVideosFolder('Q:\\Записи')
  try {
    const { page } = await start()
    await expect(page.getByText('The drive is not connected: Q:\\Записи\\MEXEDIT\\Projects')).toBeVisible()
    await close({ errors: /^(.*drive_missing.*\r?\n){5}$/ })
  } finally {
    moveVideosFolder(dirname(videos))
  }
})

test('подменённый код приложения не запускается', async () => {
  const archive = join(FOLDER, 'resources', 'app.asar')
  const original = await readFile(archive)
  const changed = Buffer.from(original)
  const position = original.indexOf('Приложение закрыто')
  expect(position).toBeGreaterThan(0)
  changed.write('ПРИЛОЖЕНИЕ', position)
  await writeFile(archive, changed)
  const report = test.info().outputPath('output.txt')
  const output = await open(report, 'w')
  try {
    const app = spawn(join(FOLDER, 'MEXEDIT.exe'), { stdio: ['ignore', output.fd, output.fd] })
    await once(app, 'exit')
    expect(app.exitCode).not.toBe(0)
    expect(await readFile(report, 'utf8')).toContain('ASAR Integrity Violation')
  } finally {
    await output.close()
    await writeFile(archive, original)
  }
})

test('обновление поверх запущенного приложения сохраняет настройки, проекты и файлы', async () => {
  const before = await start()
  await expect(before.page.getByRole('link', { name: 'Settings' })).toBeVisible()

  // Место для видео может оказаться внутри папки приложения.
  await mkdir(join(FOLDER, 'Мои клипы'))
  await writeFile(join(FOLDER, CLIP), 'видео')
  await writeFile(join(FOLDER, 'resources', 'python', 'старый модуль.py'), '')

  expect(await run(NEXT_SETUP, '/S')).toBe(0)
  expect(await lastLogLine(), 'приложение должно успеть закрыться само').toContain('Приложение закрыто')
  expect(uninstallEntries()).toEqual([expect.objectContaining({ DisplayVersion: NEXT_VERSION })])

  const files = await filesIn(FOLDER)
  expect(files.delete(CLIP), 'файл пользователя').toBe(true)
  expect(files.delete(UNINSTALLER)).toBe(true)
  expect([...files.keys()]).toEqual([...(await filesIn(PACKED)).keys()])

  const after = await start()
  await expect(after.page.getByRole('link', { name: 'Settings' })).toBeVisible()
  expect(await readFile(join(data, 'logs', 'desktop.log'), 'utf8')).toContain(`MEXEDIT ${NEXT_VERSION}`)
  await after.openProject(CONVERTED, 'Project history')
  await after.showsFrame('зелёный')
  await close()
})

test('занятый файл: удаление отменяется, приложение остаётся целым', async () => {
  const before = await filesIn(FOLDER)
  const busy = quoted(join(FOLDER, 'resources', 'licenses', 'FFmpeg.txt'))
  const command = `$file = [IO.File]::Open(${busy}, 'Open', 'Read', 'None'); 'готово'; Start-Sleep 60`
  const holder = spawn('powershell.exe', ['-NoProfile', '-Command', command], { stdio: 'pipe' })
  await new Promise((resolve) => holder.stdout.once('data', resolve))

  const code = await run(join(FOLDER, UNINSTALLER), `/S /currentuser _?=${FOLDER}`)
  holder.kill()
  expect(code).not.toBe(0)
  expect(await filesIn(FOLDER)).toEqual(before)
  expect(uninstallEntries()).toHaveLength(1)
})

test('удаление оставляет видео, проекты и настройки', async () => {
  await run(join(FOLDER, UNINSTALLER), '/currentuser /S')
  await eventually(async () => {
    expect(uninstallEntries()).toEqual([])
    expect([...(await filesIn(FOLDER)).keys()]).toEqual([CLIP])
    expect(shortcutTargets()).toEqual(['', ''])
  })
  expect(existsSync(join(data, 'mexedit.db'))).toBe(true)
  expect(await readdir(videos)).toHaveLength(5)
})

test('установка для всех пользователей', async () => {
  const folder = 'C:\\Program Files\\MEXEDIT'
  expect(await run(SETUP, '/S /allusers')).toBe(0)
  expect(uninstallEntries()).toEqual([expect.objectContaining({ Hive: 'HKLM', DisplayVersion: VERSION })])
  expect(shortcutTargets(true)).toEqual([join(folder, 'MEXEDIT.exe'), join(folder, 'MEXEDIT.exe')])

  await start(folder)
  await close({ folder })
  // Обычному пользователю писать в Program Files нельзя, поэтому приложение не должно и пытаться.
  const files = await filesIn(folder)
  expect(files.delete(UNINSTALLER)).toBe(true)
  expect(files).toEqual(await filesIn(PACKED))

  await run(join(folder, UNINSTALLER), '/allusers /S')
  await eventually(() => {
    expect(uninstallEntries()).toEqual([])
    expect(existsSync(folder)).toBe(false)
    expect(shortcutTargets(true)).toEqual(['', ''])
  })
  expect(existsSync(join(data, 'mexedit.db')), 'проекты и настройки').toBe(true)
})

test('мастер: выбор папки, запуск, удаление вместе с данными', async () => {
  const chosen = 'C:\\Стримы'
  const installation = run(SETUP, '')
  const setup = new Wizard('MEXEDIT Setup')
  await shows(setup, 'Only for me')
  await photo('setup-1-mode')
  setup.press(1)
  await shows(setup, 'Destination Folder')
  setup.type(1019, chosen)
  await photo('setup-2-folder')
  setup.press(1)
  await shows(setup, 'Run MEXEDIT', 120_000)
  await photo('setup-3-finish')
  setup.press(1)
  expect(await installation).toBe(0)

  // Приложение запускает сам мастер.
  const folder = join(chosen, 'MEXEDIT')
  await eventually(() => expect(processesIn(folder).map(({ Name }) => Name)).toContain('python.exe'))
  await sleep(3000)
  await photo('launched')

  await run(join(folder, UNINSTALLER), '/currentuser')
  const removal = new Wizard('MEXEDIT Uninstall')
  await shows(removal, 'Projects and settings are removed only if you select them below')
  removal.toggleSecond(1032)
  await photo('uninstall-1-choice')
  removal.press(1)
  await shows(removal, 'is running')
  await photo('uninstall-2-running')
  removal.press(1)
  await shows(removal, 'has been uninstalled', 60_000)
  await photo('uninstall-3-finish')
  removal.press(1)

  await eventually(() => expect(existsSync(folder)).toBe(false))
  expect(existsSync(data), 'проекты и настройки').toBe(false)
  expect(await readdir(videos), 'видео не удаляются никогда').toHaveLength(5)
  expect(await readdir(RECORDINGS), 'и исходные записи тоже').toHaveLength(2)
})

/** Относительные пути файлов и их размеры. */
async function filesIn(root: string): Promise<Map<string, number>> {
  const entries = await readdir(root, { recursive: true, withFileTypes: true })
  const paths = entries.filter((entry) => entry.isFile()).map((entry) => join(entry.parentPath, entry.name))
  const sizes = await Promise.all(paths.map(async (path) => (await stat(path)).size))
  return new Map(paths.map((path, index) => [relative(root, path), sizes[index] ?? 0] as const).sort())
}

async function start(folder = FOLDER): Promise<AppWindow> {
  const started = performance.now()
  const options = { stdio: 'ignore', detached: true } as const
  spawn(join(folder, 'MEXEDIT.exe'), [`--remote-debugging-port=${DEBUG_PORT}`], options).unref()
  const [context] = (await connect()).contexts()
  if (!context) throw new Error('У приложения нет окон')
  const page = context.pages()[0] ?? (await context.waitForEvent('page'))
  const app = await new AppWindow(page).ready()
  measure('Запуск', started)
  return app
}

async function connect(): Promise<Browser> {
  const deadline = performance.now() + 60_000
  for (;;) {
    try {
      return await chromium.connectOverCDP(`http://127.0.0.1:${DEBUG_PORT}`)
    } catch (error) {
      if (performance.now() > deadline) throw error
      await sleep(100)
    }
  }
}

/** То же, что крестик в заголовке окна. После обычной работы журнал ошибок пуст. */
async function close({ folder = FOLDER, errors = /^$/ } = {}): Promise<void> {
  await run('C:\\Windows\\System32\\taskkill.exe', '/IM MEXEDIT.exe')
  await eventually(() => expect(processesIn(folder)).toEqual([]), 15_000)
  const journal = join(data, 'logs', 'errors.log')
  expect(await readFile(journal, 'utf8').catch(() => ''), 'журнал ошибок').toMatch(errors)
  await rm(journal, { force: true })
}

async function lastLogLine(): Promise<string> {
  const log = await readFile(join(data, 'logs', 'desktop.log'), 'utf8')
  return log.trimEnd().split('\n').at(-1) ?? ''
}

const shows = (wizard: Wizard, text: string, timeout = 30_000) =>
  eventually(() => expect(wizard.text()).toContain(text), timeout)

/**
 * Ждёт, пока условие выполнится. Исключение здесь тоже повод повторить: файлы, окна и ключи реестра
 * исчезают прямо во время чтения.
 */
const eventually = (condition: () => unknown, timeout = 60_000) => expect(condition).toPass({ timeout })

/** Снимок всего экрана: рамку окна и окна установщика иначе не увидеть. */
async function photo(name: string): Promise<void> {
  const file = test.info().outputPath(`${name}.png`)
  const ffmpeg = join(BUILD, 'runtime', 'ffmpeg', 'ffmpeg.exe')
  execFileSync(ffmpeg, ['-loglevel', 'error', '-f', 'gdigrab', '-i', 'desktop', '-frames:v', '1', file])
  await test.info().attach(`${name}.png`, { path: file, contentType: 'image/png' })
}

function measure(name: string, started: number): void {
  console.log(`${name}: ${((performance.now() - started) / 1000).toFixed(1)} с`)
}

function megabytes(file: string): string {
  return (statSync(file).size / 1024 ** 2).toFixed(0)
}
