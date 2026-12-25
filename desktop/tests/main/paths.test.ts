import { join } from 'node:path'
import { describe, expect, it } from 'vitest'
import { locateBackend } from '../../src/main/backend/runtime'
import { resolveDirectories, type Environment } from '../../src/main/paths'

const base: Environment = {
  platform: 'win32',
  packaged: true,
  env: { LOCALAPPDATA: 'L', MEXEDIT_DATA_DIR: 'чужая', MEXEDIT_VIDEOS_DIR: 'чужое видео' },
  home: 'H',
  appData: 'R',
}

describe('папки приложения', () => {
  it('в Windows лежат в Local, а не в Roaming', () => {
    expect(resolveDirectories(base)).toEqual({
      data: join('L', 'MEXEDIT'),
      logs: join('L', 'MEXEDIT', 'logs'),
      shell: join('L', 'MEXEDIT', 'shell'),
      videos: null,
    })
  })

  it('находятся и без переменной LOCALAPPDATA', () => {
    expect(resolveDirectories({ ...base, env: {} }).data).toBe(join('H', 'AppData', 'Local', 'MEXEDIT'))
  })

  it('подменяются только при запуске из исходников', () => {
    const { data, videos } = resolveDirectories({ ...base, packaged: false })
    expect(data).toBe('чужая')
    expect(videos).toBe('чужое видео')
  })
})

describe('поиск backend', () => {
  it('установленное приложение использует только свои файлы', () => {
    const command = locateBackend({ platform: 'win32', packaged: true, resources: 'res', repository: 'repo' })
    expect(command.executable).toBe(join('res', 'python', 'python.exe'))
    expect(command.ffmpegDir).toBe(join('res', 'ffmpeg'))
    expect(command.args).toContain('-I')
  })

  it.each([
    ['win32', join('Scripts', 'python.exe')],
    ['linux', join('bin', 'python')],
  ] as const)('при разработке на %s берётся окружение backend', (platform, tail) => {
    const command = locateBackend({ platform, packaged: false, resources: 'res', repository: 'repo' })
    expect(command.executable).toBe(join('repo', 'backend', '.venv', tail))
    expect(command.ffmpegDir).toBeNull()
  })
})
