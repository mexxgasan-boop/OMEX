import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createLogger, redact } from '../../src/main/logger'

let folder: string

beforeEach(() => {
  folder = mkdtempSync(join(tmpdir(), 'журнал-'))
})

afterEach(() => rmSync(folder, { recursive: true, force: true }))

it('пишет строки в том же виде, что и backend', () => {
  const file = join(folder, 'logs', 'desktop.log')
  createLogger({ file }).scope('backend').warn('Порт', 5000, { a: 1 })
  expect(readFileSync(file, 'utf8')).toMatch(
    /^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d{3} \| WARN {4}\| desktop\.backend \| Порт 5000 \{ a: 1 \}\n$/,
  )
})

it('сохраняет трассировку ошибки', () => {
  const file = join(folder, 'desktop.log')
  createLogger({ file }).error('Сбой:', new Error('причина'))
  const text = readFileSync(file, 'utf8')
  expect(text).toContain('Error: причина')
  expect(text).toContain('logger.test.ts')
})

it('переносит заполненный файл и хранит ограниченное число старых', () => {
  const file = join(folder, 'desktop.log')
  const log = createLogger({ file, maxBytes: 200, backups: 2 })
  for (let index = 0; index < 12; index++) log.info(`запись ${index} ${'-'.repeat(60)}`)
  expect(readdirSync(folder).sort()).toEqual(['desktop.log', 'desktop.log.1', 'desktop.log.2'])
  expect(readFileSync(file, 'utf8')).toContain('запись 11')
})

it('недоступная папка журнала не останавливает программу', () => {
  const complain = vi.spyOn(console, 'error').mockImplementation(() => undefined)
  const file = join(folder, 'desktop.log', 'вложенный.log')
  createLogger({ file: join(folder, 'desktop.log') }).info('файл вместо папки')
  expect(() => createLogger({ file }).info('текст')).not.toThrow()
  expect(complain).toHaveBeenCalled()
  expect(existsSync(file)).toBe(false)
  complain.mockRestore()
})

it.each([
  ['Authorization: Bearer abcdefgh12345678', 'abcdefgh12345678'],
  ['{"access_token":"s3cret-value","scope":[]}', 's3cret-value'],
  ['refresh_token=s3cret-value&grant=1', 's3cret-value'],
  ["{ token: 's3cret-value' }", 's3cret-value'],
  ['oauth:s3cretvalue1', 's3cretvalue1'],
])('вымарывает секрет: %s', (text, secret) => {
  expect(redact(text)).not.toContain(secret)
  expect(redact(text)).toContain('***')
})

it('не трогает обычный текст', () => {
  const text = 'Готов: версия 0.1.0, порт 51234; tokens: 5'
  expect(redact(text)).toBe(text)
})
