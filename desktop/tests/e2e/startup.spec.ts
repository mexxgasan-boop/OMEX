import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { mkdir, rename, stat, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import electronPath from 'electron'
import { environment, expect, LAUNCH_ARGS, test } from './app'

test('первый запуск: создаёт папки, проверяет компьютер и не выдумывает данных', async ({
  launch,
  workspace,
}) => {
  const app = await (await launch()).ready()
  const { page } = app

  for (const name of ['Projects', 'Originals', 'Clips', 'Exports', 'Images']) {
    expect((await stat(join(workspace.videos, 'MEXEDIT', name))).isDirectory()).toBe(true)
  }
  const stats = page.getByRole('region', { name: 'Статистика' })
  await expect(stats).toContainText(/Найдено клипов\s*0/)
  await expect(page.getByText('Проектов пока нет.')).toBeVisible()

  const checks = page.getByRole('region', { name: 'Проверка компьютера' })
  await expect(checks.getByRole('listitem')).toHaveCount(6)
  await expect(checks.getByText(/^Версия .*\d+\.\d+/)).toBeVisible()
  await expect(page.getByRole('meter', { name: 'CPU' })).toHaveAttribute('aria-valuetext', /\d+\s%/)
})

test('повреждённая база: понятное объяснение и запуск после исправления', async ({ launch, workspace }) => {
  workspace.errors = /^.* Запуск невозможен: .* \(database_corrupted\)\r?\n$/
  await mkdir(workspace.data)
  const database = join(workspace.data, 'mexedit.db')
  await writeFile(database, 'это не база данных, '.repeat(500))

  const app = await launch()
  const problem = app.page.getByRole('main').getByRole('alert')
  await expect(problem).toContainText('База данных повреждена')
  await expect(problem).toContainText(database)
  await expect(app.status).toContainText('не работает')
  expect((await stat(database)).size).toBeGreaterThan(5000)

  // Ровно то, что советует сообщение.
  await rename(database, `${database}.old`)
  await problem.getByRole('button', { name: 'Запустить снова' }).click()
  await app.ready()
  await expect(app.page.getByText('Проектов пока нет.')).toBeVisible()
})

test('второй экземпляр не запускается, а показывает первый', async ({ launch, workspace }) => {
  const app = await (await launch()).ready()
  const onScreen = () =>
    app.electron.evaluate(({ BrowserWindow }) => {
      const window = BrowserWindow.getAllWindows()[0]
      return window?.isVisible() && !window.isMinimized()
    })
  for (const action of ['minimize', 'hide'] as const) {
    await app.electron.evaluate(({ BrowserWindow }, name) => {
      BrowserWindow.getAllWindows()[0]?.[name]()
    }, action)
    const second = spawn(electronPath as unknown as string, LAUNCH_ARGS, {
      env: environment(workspace),
      stdio: 'ignore',
    })
    const [code] = (await once(second, 'exit')) as [number]
    expect(code).toBe(0)
    await expect.poll(onScreen, action).toBe(true)
  }
  await expect(app.status).toContainText('работает')
})

test('окно открывается там же и того же размера', async ({ launch }) => {
  const first = await (await launch()).ready()
  await first.electron.evaluate(({ BrowserWindow, screen }) => {
    // Окно шире экрана приложение при запуске уменьшает.
    const width = Math.min(1100, screen.getPrimaryDisplay().workArea.width)
    BrowserWindow.getAllWindows()[0]?.setBounds({ x: 60, y: 40, width, height: 700 })
  })
  const size = (app: typeof first) =>
    app.electron.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0]?.getNormalBounds())
  const expected = await size(first)
  await first.close()

  const second = await (await launch()).ready()
  expect(await size(second)).toEqual(expected)
})
