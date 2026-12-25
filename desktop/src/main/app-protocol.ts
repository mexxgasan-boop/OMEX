import { readFile } from 'node:fs/promises'
import { extname, join, normalize, sep } from 'node:path'
import { protocol } from 'electron'

/** Собственная схема вместо file://: у страницы есть настоящий источник, который проверяет backend. */
export const APP_ORIGIN = 'app://mexedit'

const TYPES: Record<string, string> = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.woff2': 'font/woff2',
}

const BACKEND = 'http://127.0.0.1:*'

const CONTENT_SECURITY_POLICY = [
  "default-src 'none'",
  "script-src 'self'",
  // Radix вставляет небольшие стили прямо в страницу.
  "style-src 'self' 'unsafe-inline'",
  "font-src 'self'",
  `img-src 'self' data: blob: ${BACKEND}`,
  `media-src blob: ${BACKEND}`,
  `connect-src ${BACKEND} ws://127.0.0.1:*`,
  "base-uri 'none'",
  "form-action 'none'",
  "frame-ancestors 'none'",
].join('; ')

/** Вызывается до готовности приложения: позже Electron новые схемы не принимает. */
export function registerAppScheme(): void {
  protocol.registerSchemesAsPrivileged([
    { scheme: 'app', privileges: { standard: true, secure: true, supportFetchAPI: true, stream: true } },
  ])
}

export function serveApp(root: string): void {
  protocol.handle('app', ({ url }) => serveFile(root, url))
}

export async function serveFile(root: string, url: string): Promise<Response> {
  try {
    const { host, pathname } = new URL(url)
    const file = normalize(join(root, decodeURIComponent(pathname === '/' ? '/index.html' : pathname)))
    const type = TYPES[extname(file)]
    if (type && host === new URL(APP_ORIGIN).host && file.startsWith(root + sep)) {
      return new Response(new Uint8Array(await readFile(file)), {
        headers: {
          'Content-Type': type,
          'Content-Security-Policy': CONTENT_SECURITY_POLICY,
          'X-Content-Type-Options': 'nosniff',
        },
      })
    }
  } catch {
    // Неверный адрес или нет такого файла: ответ тот же.
  }
  return new Response(null, { status: 404 })
}
