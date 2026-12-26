import { execFile } from 'node:child_process'
import { open, readFile, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { promisify } from 'node:util'
import type { Locator } from '@playwright/test'

// Записи для проверок делает FFmpeg: в публичном репозитории видео быть не должно.

/** Та же сборка, что и в поставке. Она только для Windows, а в Linux FFmpeg берётся из PATH. */
export const FFMPEG =
  process.platform === 'win32' ? resolve('..', 'build', 'runtime', 'ffmpeg', 'ffmpeg.exe') : 'ffmpeg'

const ffmpeg = (...args: string[]) =>
  promisify(execFile)(FFMPEG, ['-v', 'error', '-nostdin', '-y', ...args], { windowsHide: true })

const X264 = ['-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', '-g', '20']

export const CODECS = {
  h264: [...X264, '-c:a', 'aac'],
  h264Pcm: [...X264, '-c:a', 'pcm_s16le'],
  /** Так OBS пишет «Фрагментированный MP4». */
  inParts: [...X264, '-c:a', 'aac', '-movflags', 'frag_keyframe+empty_moov+delay_moov'],
  /** Окно показывает его только с подходящей видеокартой. */
  hevc: ['-c:v', 'libx265', '-preset', 'ultrafast', '-x265-params', 'log-level=none', '-c:a', 'libopus'],
  /** Такие файлы окно не открывает вовсе. */
  mpeg4: ['-c:v', 'mpeg4', '-c:a', 'libmp3lame'],
  silent: [...X264, '-an'],
  onlySound: ['-vn', '-c:a', 'libmp3lame'],
}

const COLORS = ['red', 'lime', 'blue']

/** Запись, у которой каждая треть своего цвета: красная, зелёная, синяя. По кадру видно, с какого он места. */
export async function makeRecording(
  path: string,
  codecs = CODECS.h264,
  { seconds = 30, size = '320x180', colors = COLORS } = {},
) {
  const parts = colors.map((color) => `color=${color}:s=${size}:r=10:d=${seconds / 3}`)
  const picture = `${parts.map((part, index) => `${part}[p${index}]`).join(';')};[p0][p1][p2]concat=n=3`
  const sound = `sine=frequency=440:sample_rate=48000:duration=${seconds}`
  await ffmpeg('-f', 'lavfi', '-i', picture, '-f', 'lavfi', '-i', sound, ...codecs, path)
}

/** Многочасовая запись: одна и та же минута повторяется без перекодирования, поэтому это быстро. */
export async function makeLongRecording(path: string, minute: string, hours: number) {
  // Сжатие с потерями добавляет к звуку доли секунды, и за сотни повторов цвета сбились бы с минут.
  await makeRecording(minute, [...X264, '-c:a', 'flac', '-ar', '8000'], { seconds: 60, size: '160x90' })
  await ffmpeg('-stream_loop', String(hours * 60 - 1), '-i', minute, '-c', 'copy', path)
}

/** Портит середину файла, как бывает при сбое диска. */
export async function damage(path: string) {
  const { length } = await readFile(path)
  const file = await open(path, 'r+')
  await file.write(Buffer.alloc(Math.floor(length / 20)), 0, null, Math.floor(length / 2))
  await file.close()
}

/** Портит оглавление одной из частей: картинка и звук в ней остались, но найти их уже нельзя. */
export async function damagePart(path: string, number: number) {
  const data = await readFile(path)
  let name = -1
  for (let count = 0; count <= number; count++) name = data.indexOf('moof', name + 1)
  data.fill(0x55, name - 4, name + 300)
  await writeFile(path, data)
}

/** Не видео, хотя называется как видео. */
export const makeText = (path: string) => writeFile(path, 'Список дел на стрим\n'.repeat(200))

export type Color = 'красный' | 'зелёный' | 'синий' | 'другой'

/**
 * Цвет кадра, который сейчас на экране. Прочитать его из самого видео браузер не даёт: оно приходит
 * не с того адреса, что страница.
 */
export async function colorOf(video: Locator): Promise<Color> {
  const picture = (await video.screenshot()).toString('base64')
  const [red = 0, green = 0, blue = 0] = await video.page().evaluate(async (data) => {
    const bytes = Uint8Array.from(atob(data), (char) => char.charCodeAt(0))
    const image = await createImageBitmap(new Blob([bytes], { type: 'image/png' }))
    const context = new OffscreenCanvas(1, 1).getContext('2d')
    // Не середина: там бывает знак загрузки.
    context?.drawImage(image, image.width / 4, image.height / 4, 1, 1, 0, 0, 1, 1)
    return [...(context?.getImageData(0, 0, 1, 1).data ?? [])]
  }, picture)
  if (red > 180 && green < 90 && blue < 90) return 'красный'
  if (green > 180 && red < 90 && blue < 90) return 'зелёный'
  if (blue > 180 && red < 90 && green < 90) return 'синий'
  return 'другой'
}
