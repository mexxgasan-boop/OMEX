import { create } from 'zustand'
import type { BackendState, MexeditBridge } from '../../../shared/bridge'
import { setApiPort } from '../api/client'
import { openEventStream } from '../api/event-stream'
import type { BackendEvent, SystemMetrics } from '../api/types'
import { loadProjects, projectChanged, receiveJob, reloadProjects } from './projects'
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
      onOnline: (online) => {
        useBackend.setState(online ? { online } : { online, metrics: null })
        // Событий, которые были до подключения, окно не получит.
        if (online) void reloadProjects()
      },
      onEvent: receive,
    })
    void loadProjects()
    useSettings
      .getState()
      .load()
      .catch((error: unknown) => bridge.log('error', `Настройки не загружены: ${String(error)}`))
  }

  // Пока окно было свёрнуто, файл записи могли перенести или удалить.
  const recheck = () => {
    if (useBackend.getState().state.phase === 'ready') void loadProjects()
  }
  window.addEventListener('focus', recheck)
  const unsubscribe = bridge.backend.onState(apply)
  void bridge.backend.getState().then((state) => {
    // Если уведомление успело раньше, оно новее ответа.
    if (applied === undefined) apply(state)
  })
  return () => {
    window.removeEventListener('focus', recheck)
    unsubscribe()
    closeStream?.()
    setApiPort(null)
  }
}

function receive(event: BackendEvent): void {
  switch (event.type) {
    case 'system.metrics':
      useBackend.setState({ metrics: event.data })
      break
    case 'settings.changed':
      useSettings.getState().receive(event.data)
      break
    case 'job.updated':
      receiveJob(event.data)
      break
    case 'project.changed':
      void projectChanged(event.data.id)
  }
}

/** Порт работающего backend или null. Меняется при перезапуске, поэтому годится как признак «загрузить заново». */
export const useBackendPort = () => useBackend(({ state }) => (state.phase === 'ready' ? state.port : null))
