import { join } from 'node:path'

export interface Directories {
  /** База, журналы, резервные копии, модели. */
  data: string
  logs: string
  /** Кэш и служебные файлы Chromium. Удалять можно без последствий. */
  shell: string
  /** Замена системной папке «Видео». Саму её ищет backend: Electron не знает пути, если диск отключён. */
  videos: string | null
}

export interface Environment {
  platform: NodeJS.Platform
  packaged: boolean
  env: NodeJS.ProcessEnv
  home: string
  /** %APPDATA% в Windows, ~/.config в Linux. */
  appData: string
}

export function resolveDirectories({ platform, packaged, env, home, appData }: Environment): Directories {
  // Модели и база занимают гигабайты, поэтому в Windows им место в Local, а не в Roaming:
  // содержимое Roaming в корпоративных сетях копируется на сервер при каждом входе.
  const local = platform === 'win32' ? (env.LOCALAPPDATA ?? join(home, 'AppData', 'Local')) : appData
  // Подмена папок нужна только автоматическим проверкам и разработке.
  const overrides = packaged ? {} : { data: env.MEXEDIT_DATA_DIR, videos: env.MEXEDIT_VIDEOS_DIR }
  const data = overrides.data ?? join(local, 'MEXEDIT')
  return {
    data,
    logs: join(data, 'logs'),
    shell: join(data, 'shell'),
    videos: overrides.videos ?? null,
  }
}
