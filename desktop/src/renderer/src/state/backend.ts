import { create } from 'zustand'
import type { BackendState, MexeditBridge } from '../../../shared/bridge'
import { setApiPort } from '../api/client'
import { openEventStream } from '../api/event-stream'
import type { SystemMetrics } from '../api/types'
import { useSettings } from './settings'

interface BackendStore {
  state: BackendState
  /** Поток событий открыт: показания в окне свежие. */
  online: boolean
  metrics: SystemMetrics | null
}

export const useBackend = create<BackendStore>(() => ({
  state: { phase: 'starting' },
  online: false,
  metrics: null,
}))

/** Связывает окно с backend: следит за процессом, открывает поток событий. Возвращает отключение. */
export function followBackend(bridge: MexeditBridge): () => void {
  let closeStream: (() => void) | undefined
  let applied: string | undefined

  function apply(state: BackendState) {
    // Ответ на вопрос о текущем состоянии и уведомление о нём же могут прийти оба.
    const key = JSON.stringify(state)
    if (key === applied) return
    applied = key
    closeStream?.()
    closeStream = undefined
    const port = state.phase === 'ready' ? state.port : null
    setApiPort(port)
    useBackend.setState({ state, online: false, metrics: null })
    if (port === null) return
    closeStream = openEventStream(port, {
      onOnline: (online) => useBackend.setState(online ? { online } : { online, metrics: null }),
      onEvent: (event) => {
        if (event.type === 'system.metrics') useBackend.setState({ metrics: event.data })
        else useSettings.getState().receive(event.data)
      },
    })
    useSettings
      .getState()
      .load()
      .catch((error: unknown) => bridge.log('error', `Настройки не загружены: ${String(error)}`))
  }

  const unsubscribe = bridge.backend.onState(apply)
  void bridge.backend.getState().then((state) => {
    // Если уведомление успело раньше, оно новее ответа.
    if (applied === undefined) apply(state)
  })
  return () => {
    unsubscribe()
    closeStream?.()
    setApiPort(null)
  }
}

/** Порт работающего backend или null. Меняется при перезапуске, поэтому годится как признак «загрузить заново». */
export const useBackendPort = () => useBackend(({ state }) => (state.phase === 'ready' ? state.port : null))
