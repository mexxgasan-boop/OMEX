import { readdir, readFile } from 'node:fs/promises'
import { join } from 'node:path'
import type { MexeditBridge } from '../../src/shared/bridge'
import { expect, test, type MexeditApp } from './app'

async function backendUrl({ page }: MexeditApp): Promise<string> {
  const state = await page.evaluate(() =>
    (window as unknown as { mexedit: MexeditBridge }).mexedit.backend.getState(),
  )
  if (state.phase !== 'ready') throw new Error(`Backend не готов: ${state.phase}`)
  return `http://127.0.0.1:${state.port}`
}

test('посторонняя программа не получает доступа к backend', async ({ launch, workspace }) => {
  workspace.errors = /^(.* Отклонён запрос \/api\/settings: (token|origin)\r?\n){4}$/
  const app = await (await launch()).ready()
  const url = `${await backendUrl(app)}/api/settings`
  const status = async (headers: Record<string, string>) => (await fetch(url, { headers })).status
  expect(await status({})).toBe(401)
  expect(await status({ Authorization: `Bearer ${'A'.repeat(43)}` })).toBe(401)
  expect(await status({ Origin: 'app://mexedit' })).toBe(401)
  expect(await status({ Origin: 'https://example.com' })).toBe(403)
  // Само окно при этом работает.
  expect(await app.page.evaluate(async (target) => (await fetch(target)).status, url)).toBe(200)
})

test('у окна нет доступа к Node, к токену и к внешней сети', async ({ launch, workspace }) => {
  const app = await (await launch()).ready()
  const { page } = app
  expect(
    await page.evaluate(() => ['require', 'process', 'module'].filter((name) => name in window)),
  ).toEqual([])

  const reach = (address: string) =>
    page.evaluate(async (target) => {
      try {
        await fetch(target, { mode: 'no-cors' })
        return 'открыто'
      } catch {
        return 'закрыто'
      }
    }, address)
  expect(await reach('https://example.com/')).toBe('закрыто')
  expect(await reach('http://127.0.0.1:9/')).toBe('закрыто')
  expect(await reach('file:///etc/hosts')).toBe('закрыто')

  // Токен — 43 символа base64url. Его подставляет главный процесс, поэтому в журналах ему взяться неоткуда.
  const logs = join(workspace.data, 'logs')
  for (const name of await readdir(logs)) {
    expect(await readFile(join(logs, name), 'utf8')).not.toMatch(/Bearer|[\w-]{43}/)
  }
})

test('окно нельзя увести с приложения', async ({ launch }) => {
  const app = await (await launch()).ready()
  const { page } = app
  const address = page.url()
  const leave = (target: string) =>
    page.evaluate((url) => {
      location.href = url
    }, target)
  await leave('https://example.com/')
  await leave('file:///etc/hosts')
  expect(await page.evaluate(() => window.open('https://example.com/'))).toBeNull()

  // Содержимое читается напрямую: Playwright ждал бы окончания перехода, который приложение отменило.
  const content = await page.evaluate(() => [location.href, document.body.textContent])
  expect(content[0]).toBe(address)
  expect(content[1]).toContain('работает')
  expect(await app.electron.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows().length)).toBe(1)
})
