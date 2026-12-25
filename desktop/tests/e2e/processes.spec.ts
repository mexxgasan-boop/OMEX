import { rm } from 'node:fs/promises'
import { join } from 'node:path'
import { backendPid, expect, isRunning, test, waitForExit } from './app'

test('после закрытия окна не остаётся ни одного процесса', async ({ launch, workspace }) => {
  const app = await (await launch()).ready()
  const metrics = await app.electron.evaluate(({ app }) => app.getAppMetrics().map(({ pid }) => pid))
  const processes = [...metrics, await backendPid(workspace)]
  expect(processes.every(isRunning)).toBe(true)
  await app.close()
  await Promise.all(processes.map((pid) => waitForExit(pid)))
})

test('упавший backend перезапускается, окно продолжает работать', async ({ launch, workspace }) => {
  const app = await (await launch()).ready()
  await app.open('Настройки', 'Сохранение')
  const folder = app.page.getByText(join(workspace.videos, 'MEXEDIT', 'Projects'))
  await expect(folder).toBeVisible()

  const first = await backendPid(workspace)
  process.kill(first, 'SIGKILL')
  await expect(app.status).toContainText('перезапускается')
  await app.ready()
  await expect(folder).toBeVisible()
  expect(await backendPid(workspace)).not.toBe(first)
})

test('backend не остаётся в памяти, если Electron завершился аварийно', async ({ launch, workspace }) => {
  const app = await (await launch()).ready()
  const backend = await backendPid(workspace)
  // app.electron.process() не подходит: в Windows это cmd.exe, через который Playwright запускает Electron.
  const main = await app.electron.evaluate(() => process.pid)
  const exited = app.electron.waitForEvent('close')
  process.kill(main, 'SIGKILL')
  await exited
  await waitForExit(backend)
})

test('перезапуск из диагностики поднимает новый процесс', async ({ launch, workspace }) => {
  const app = await (await launch()).ready()
  const first = await backendPid(workspace)
  await app.open('Настройки', 'Диагностика')
  await app.page.getByRole('button', { name: 'Перезапустить' }).click()
  await waitForExit(first)
  await app.ready()
  expect(await backendPid(workspace)).not.toBe(first)
})

test('пропавшая папка видна на главной и создаётся заново', async ({ launch, workspace }) => {
  const app = await (await launch()).ready()
  await rm(join(workspace.videos, 'MEXEDIT', 'Exports'), { recursive: true })
  await app.page.getByRole('button', { name: 'Проверить снова' }).click()
  await expect(app.page.getByText(/^Папка не найдена: .*Exports$/)).toBeVisible()
  await app.page.getByRole('link', { name: 'Настроить папки' }).click()
  await app.page.getByRole('button', { name: 'Создать папку' }).click()
  await expect(app.page.getByText('Не найдена')).toHaveCount(0)
})
