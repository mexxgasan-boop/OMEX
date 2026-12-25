import type { BackendEvent } from './types'

interface Handlers {
  onOnline: (online: boolean) => void
  onEvent: (event: BackendEvent) => void
}

const RECONNECT_MS = 1000

/** Поток событий backend. После обрыва соединяется снова, пока его не закроют. */
export function openEventStream(port: number, { onOnline, onEvent }: Handlers): () => void {
  let closed = false
  let timer: ReturnType<typeof setTimeout> | undefined
  let socket: WebSocket

  function open() {
    socket = new WebSocket(`ws://127.0.0.1:${port}/api/events`)
    socket.onopen = () => onOnline(true)
    socket.onmessage = ({ data }) => onEvent(JSON.parse(String(data)) as BackendEvent)
    socket.onclose = () => {
      if (closed) return
      onOnline(false)
      timer = setTimeout(open, RECONNECT_MS)
    }
  }

  open()
  return () => {
    closed = true
    clearTimeout(timer)
    socket.close()
  }
}
