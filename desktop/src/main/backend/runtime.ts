import { existsSync } from 'node:fs'
import { join } from 'node:path'

export interface BackendCommand {
  executable: string
  args: string[]
  /** null — FFmpeg ищется в PATH (только при разработке). */
  ffmpegDir: string | null
}

interface Location {
  platform: NodeJS.Platform
  packaged: boolean
  /** Папка resources установленного приложения. */
  resources: string
  /** Корень репозитория, когда приложение запущено из исходников. */
  repository: string
}

// -I отключает переменные PYTHON*, пользовательские пакеты и текущую папку: установленный у пользователя
// Python не может повлиять на наш. -X utf8 нужен для русских путей независимо от языка Windows.
const ARGS = ['-I', '-X', 'utf8', '-m', 'mexedit']

export function locateBackend({ platform, packaged, resources, repository }: Location): BackendCommand {
  if (packaged) {
    return {
      executable: join(resources, 'python', 'python.exe'),
      args: ARGS,
      ffmpegDir: join(resources, 'ffmpeg'),
    }
  }
  const python = platform === 'win32' ? ['Scripts', 'python.exe'] : ['bin', 'python']
  const ffmpeg = join(repository, 'build', 'runtime', 'ffmpeg')
  return {
    executable: join(repository, 'backend', '.venv', ...python),
    args: ARGS,
    ffmpegDir: platform === 'win32' && existsSync(ffmpeg) ? ffmpeg : null,
  }
}
