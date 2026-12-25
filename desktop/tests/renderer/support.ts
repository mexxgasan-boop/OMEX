import { vi } from 'vitest'
import type { BackendState, MexeditBridge } from '../../src/shared/bridge'
import { setApiPort } from '../../src/renderer/src/api/client'
import type { ErrorInfo, Settings, SettingsView } from '../../src/renderer/src/api/types'
import { useBackend } from '../../src/renderer/src/state/backend'
import { useSettings } from '../../src/renderer/src/state/settings'
import { useToasts } from '../../src/renderer/src/state/toasts'

export const PORT = 4321

export const DEFAULTS: Settings = {
  interface: { language: 'ru' },
  storage: {
    projects_dir: 'C:\\Videos\\MEXEDIT\\Projects',
    originals_dir: 'C:\\Videos\\MEXEDIT\\Originals',
    clips_dir: 'C:\\Videos\\MEXEDIT\\Clips',
    exports_dir: 'C:\\Videos\\MEXEDIT\\Exports',
    images_dir: 'C:\\Videos\\MEXEDIT\\Images',
    models_dir: 'C:\\Data\\models',
  },
  video: {
    resolution: '1080x1920',
    fps: 60,
    container: 'mp4',
    codec: 'h264',
    quality: 'high',
    bitrate_mbps: null,
    encoder: 'auto',
    export_mode: 'balanced',
  },
  ai: {
    speech_model: 'auto',
    speech_language: 'auto',
    laughter_sensitivity: 50,
    visual_sensitivity: 50,
    min_clip_score: 60,
    min_event_seconds: 1,
    merge_window_seconds: 8,
    weights: { laughter: 25, streamer_reaction: 20, chat: 20, speech: 15, visual: 10, other_audio: 10 },
  },
  live: {
    autostart: false,
    automation: 'detect_only',
    buffer_seconds: 120,
    pre_event_seconds: 15,
    post_event_seconds: 45,
    chat_min_messages: 2,
    chat_min_users: 2,
    chat_window_seconds: 5,
    score_threshold: 60,
    video_source: null,
    audio_source: null,
  },
  performance: {
    use_gpu: true,
    cpu_limit_percent: 75,
    max_parallel_jobs: 1,
    max_memory_gb: null,
    nvenc_preset: 'p5',
    low_resource_mode: false,
  },
}

type Answer = (body: unknown) => unknown

/** Ответ с ошибкой в том виде, в каком её отдаёт backend. */
export class Refusal {
  readonly info: ErrorInfo
  constructor(code: string, rest: Partial<ErrorInfo> = {}) {
    this.info = { code, message: `сообщение ${code}`, details: {}, fields: [], ...rest }
  }
}

/**
 * Заменяет сеть, чтобы проверять только интерфейс. Вместе с настоящим backend он проверяется в tests/e2e.
 * Запрос, для которого ответа нет, завершается так же, как при потере связи.
 */
export function fakeApi(answers: Record<string, Answer> = {}) {
  let values = structuredClone(DEFAULTS)
  const view = (): SettingsView => ({ values, defaults: DEFAULTS })
  const requests: { route: string; body: unknown }[] = []
  const routes: Record<string, Answer> = {
    'GET /api/settings': view,
    'PATCH /api/settings': (body) => {
      const next = structuredClone(values) as unknown as Record<string, Record<string, unknown>>
      for (const [section, patch] of Object.entries(body as Record<string, Record<string, unknown>>)) {
        for (const [name, value] of Object.entries(patch)) {
          const target = next[section] ?? {}
          target[name] = name === 'weights' ? { ...(target[name] as object), ...(value as object) } : value
        }
      }
      values = next as unknown as Settings
      return view()
    },
    'POST /api/settings/reset': (body) => {
      const { section } = body as { section: keyof Settings }
      values = { ...values, [section]: DEFAULTS[section] }
      return view()
    },
    ...answers,
  }

  vi.stubGlobal('fetch', async (request: Request) => {
    const route = `${request.method} ${new URL(request.url).pathname}`
    const text = await request.text()
    const body: unknown = text ? JSON.parse(text) : null
    requests.push({ route, body })
    const answer = routes[route]
    if (!answer) throw new TypeError('Failed to fetch')
    const result = await answer(body)
    return result instanceof Refusal
      ? Response.json({ error: result.info }, { status: 422 })
      : Response.json(result)
  })
  return { requests, sent: (route: string) => requests.filter((item) => item.route === route) }
}

/** Окно подключено к работающему backend, настройки загружены. */
export async function connect(): Promise<void> {
  setApiPort(PORT)
  useBackend.setState({
    state: { phase: 'ready', port: PORT, version: '0.1.0' },
    online: true,
    metrics: { cpu_percent: 12, gpu_percent: null, memory_percent: 40 },
  })
  await useSettings.getState().load()
}

export function resetStores(): void {
  setApiPort(null)
  useBackend.setState({ state: { phase: 'starting' }, online: false, metrics: null })
  useSettings.setState({ view: null, saves: 0 })
  useToasts.setState({ items: [] })
}

/** Мост к главному процессу. Возвращает и способ сообщить окну о новом состоянии backend. */
export function fakeBridge(initial: BackendState = { phase: 'starting' }) {
  const listeners = new Set<(state: BackendState) => void>()
  const bridge = {
    backend: {
      getState: vi.fn(() => Promise.resolve(initial)),
      onState: vi.fn((listener: (state: BackendState) => void) => {
        listeners.add(listener)
        return () => listeners.delete(listener)
      }),
      restart: vi.fn(() => Promise.resolve()),
    },
    pickFolder: vi.fn<MexeditBridge['pickFolder']>(() => Promise.resolve(null)),
    openFolder: vi.fn<MexeditBridge['openFolder']>(() => Promise.resolve(true)),
    log: vi.fn<MexeditBridge['log']>(),
  }
  vi.stubGlobal('mexedit', bridge)
  return { bridge, announce: (state: BackendState) => listeners.forEach((listener) => listener(state)) }
}
