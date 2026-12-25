import { readFileSync, writeFileSync } from 'node:fs'
import type { Rectangle } from 'electron'

export interface WindowState extends Partial<Rectangle> {
  width: number
  height: number
  maximized: boolean
}

export const MIN_WIDTH = 1024
export const MIN_HEIGHT = 640
const DEFAULT: WindowState = { width: 1440, height: 900, maximized: false }

/** Сколько пикселей окна должно попадать на экран, чтобы его можно было найти и перетащить. */
const VISIBLE = 120

/**
 * Приводит сохранённое положение к подключённым экранам: монитор могли отключить
 * или сменить на меньший, и окно открылось бы за краем.
 */
export function fitToScreens(
  saved: WindowState,
  areas: readonly Rectangle[],
  primary: Rectangle,
): WindowState {
  const { x, y, maximized } = saved
  const home =
    x === undefined || y === undefined
      ? undefined
      : areas.find(
          (area) =>
            x + saved.width > area.x + VISIBLE &&
            x < area.x + area.width - VISIBLE &&
            y >= area.y &&
            y < area.y + area.height - VISIBLE,
        )
  const area = home ?? primary
  const size = {
    width: Math.max(MIN_WIDTH, Math.min(saved.width, area.width)),
    height: Math.max(MIN_HEIGHT, Math.min(saved.height, area.height)),
  }
  // Без координат Electron поставит окно по центру основного экрана.
  return home ? { x, y, ...size, maximized } : { ...size, maximized }
}

export function loadWindowState(file: string): WindowState {
  try {
    const data = JSON.parse(readFileSync(file, 'utf8')) as Record<string, unknown>
    const { x, y, width, height, maximized } = data
    if (isSize(width) && isSize(height)) {
      const state = { width, height, maximized: maximized === true }
      return Number.isInteger(x) && Number.isInteger(y) ? { ...state, x: x as number, y: y as number } : state
    }
  } catch {
    // Файла ещё нет или он испорчен.
  }
  return DEFAULT
}

export function saveWindowState(file: string, state: WindowState): void {
  writeFileSync(file, JSON.stringify(state))
}

function isSize(value: unknown): value is number {
  return Number.isInteger(value) && (value as number) > 0
}
