import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { fitToScreens, loadWindowState, saveWindowState } from '../../src/main/window-state'

const main = { x: 0, y: 0, width: 1920, height: 1040 }
const second = { x: 1920, y: 0, width: 1280, height: 1024 }

describe('положение окна', () => {
  it('сохраняется на втором мониторе', () => {
    const saved = { x: 2000, y: 50, width: 1100, height: 800, maximized: true }
    expect(fitToScreens(saved, [main, second], main)).toEqual(saved)
  })

  it('возвращается на основной экран, если монитор отключили', () => {
    const saved = { x: 2000, y: 50, width: 1100, height: 800, maximized: false }
    expect(fitToScreens(saved, [main], main)).toEqual({ width: 1100, height: 800, maximized: false })
  })

  it.each([
    ['заголовок выше экрана', { x: 100, y: -300 }],
    ['видна только узкая полоса', { x: 1890, y: 100 }],
  ])('исправляется, если %s', (_name, position) => {
    const saved = { ...position, width: 1200, height: 800, maximized: false }
    expect(fitToScreens(saved, [main], main)).toEqual({ width: 1200, height: 800, maximized: false })
  })

  it('размер не превышает экран и не меньше допустимого', () => {
    const small = { x: 0, y: 0, width: 1366, height: 728 }
    expect(fitToScreens({ width: 1440, height: 900, maximized: false }, [small], small)).toMatchObject({
      width: 1366,
      height: 728,
    })
    expect(fitToScreens({ width: 10, height: 10, maximized: false }, [main], main)).toMatchObject({
      width: 1024,
      height: 640,
    })
  })
})

describe('файл состояния', () => {
  let folder: string
  let file: string

  beforeEach(() => {
    folder = mkdtempSync(join(tmpdir(), 'mexedit-'))
    file = join(folder, 'window.json')
  })
  afterEach(() => rmSync(folder, { recursive: true, force: true }))

  it('читается обратно', () => {
    const state = { x: 5, y: 6, width: 1200, height: 800, maximized: true }
    saveWindowState(file, state)
    expect(loadWindowState(file)).toEqual(state)
  })

  it.each(['', '{', 'null', '{"width":"1","height":2}', '{"width":-5,"height":100}'])(
    'испорченный (%s) заменяется стандартным',
    (content) => {
      writeFileSync(file, content)
      expect(loadWindowState(file)).toEqual({ width: 1440, height: 900, maximized: false })
    },
  )
})
