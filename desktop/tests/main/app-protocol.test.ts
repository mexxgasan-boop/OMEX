import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterAll, beforeAll, expect, it, vi } from 'vitest'

vi.mock('electron', () => ({ protocol: {} }))
const { serveFile } = await import('../../src/main/app-protocol')

let folder: string
let root: string

beforeAll(() => {
  folder = mkdtempSync(join(tmpdir(), 'mexedit-'))
  root = join(folder, 'renderer')
  mkdirSync(join(root, 'assets'), { recursive: true })
  writeFileSync(join(root, 'index.html'), '<!doctype html>')
  writeFileSync(join(root, 'assets', 'app.js'), 'export {}')
  writeFileSync(join(root, 'secret.txt'), 'секрет')
  writeFileSync(join(folder, 'outside.js'), 'чужой')
})

afterAll(() => rmSync(folder, { recursive: true, force: true }))

it.each([
  ['app://mexedit/', 'text/html; charset=utf-8'],
  ['app://mexedit/index.html#/settings', 'text/html; charset=utf-8'],
  ['app://mexedit/assets/app.js?v=1', 'text/javascript; charset=utf-8'],
])('отдаёт %s', async (url, type) => {
  const response = await serveFile(root, url)
  expect(response.status).toBe(200)
  expect(response.headers.get('content-type')).toBe(type)
  expect(response.headers.get('content-security-policy')).toContain("default-src 'none'")
})

it.each([
  'app://mexedit/missing.js',
  'app://mexedit/secret.txt',
  'app://mexedit/../outside.js',
  'app://mexedit/%2e%2e/outside.js',
  'app://mexedit/..%2foutside.js',
  'app://mexedit/..%5coutside.js',
  'app://mexedit/%E0%A4%A',
  'app://other/index.html',
])('не отдаёт %s', async (url) => {
  expect((await serveFile(root, url)).status).toBe(404)
})
