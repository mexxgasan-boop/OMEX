import { app, type Session } from 'electron'
import type { BackendConnection } from './backend/process'
import type { Logger } from './logger'

/**
 * Закрывает внешнюю сеть всему Chromium, а не только страницам: часть запросов он делает сам.
 * Например, словарь правописания скачивается с серверов Google ещё до того, как это можно запретить
 * настройкой. Вызывается до готовности приложения.
 *
 * Twitch и загрузка моделей этим не затронуты: с ними работает backend.
 */
export function isolateChromium(): void {
  app.commandLine.appendSwitch(
    'host-resolver-rules',
    'MAP * ~NOTFOUND , EXCLUDE 127.0.0.1 , EXCLUDE localhost',
  )
  // Прокси разрешал бы имена сам, в обход правила выше; для 127.0.0.1 он не нужен.
  app.commandLine.appendSwitch('no-proxy-server')
}

/** Окну нужно только копировать текст в буфер обмена и показывать запись на весь экран. */
const PERMISSIONS = new Set(['clipboard-sanitized-write', 'fullscreen'])
const LOCAL_SCHEMES = new Set(['app:', 'data:', 'blob:', 'devtools:'])

/**
 * Сеть окна: доступны только файлы приложения и собственный backend.
 *
 * Токен подставляется здесь, на стороне главного процесса. Окно его не знает, поэтому он не утечёт
 * ни через ошибку в интерфейсе, ни через сообщение об ошибке. Так же авторизуются WebSocket и <video>,
 * которым из JavaScript заголовок задать нельзя.
 */
export class SessionGuard {
  readonly #session: Session
  readonly #hosts: Set<string>
  #backendHost: string | null = null

  constructor(session: Session, log: Logger, devServer: string | null) {
    this.#session = session
    this.#hosts = new Set(devServer ? [new URL(devServer).host] : [])

    session.webRequest.onBeforeRequest(({ url }, respond) => {
      const allowed = this.allows(url)
      if (!allowed) log.warn(`Запрос во внешнюю сеть запрещён: ${new URL(url).origin}`)
      respond({ cancel: !allowed })
    })
    session.setPermissionRequestHandler((_contents, permission, respond) => {
      respond(PERMISSIONS.has(permission))
    })
    session.setPermissionCheckHandler((_contents, permission) => PERMISSIONS.has(permission))
    session.setSpellCheckerEnabled(false)
    session.on('will-download', (event) => event.preventDefault())
  }

  allows(url: string): boolean {
    const { protocol, host } = new URL(url)
    return LOCAL_SCHEMES.has(protocol) || host === this.#backendHost || this.#hosts.has(host)
  }

  /** Вызывается при каждом запуске backend: порт и токен всегда новые. */
  connect(connection: BackendConnection | null): void {
    if (!connection) {
      this.#backendHost = null
      this.#session.webRequest.onBeforeSendHeaders(null)
      return
    }
    const host = `127.0.0.1:${connection.port}`
    this.#backendHost = host
    this.#session.webRequest.onBeforeSendHeaders(
      { urls: [`http://${host}/*`, `ws://${host}/*`] },
      ({ requestHeaders }, respond) => {
        respond({ requestHeaders: { ...requestHeaders, Authorization: `Bearer ${connection.token}` } })
      },
    )
  }
}
