import { useCallback, useEffect, useState } from 'react'
import { ApiError } from '../api/client'
import { useBackendPort } from './backend'

interface Loaded<T> {
  data: T | null
  error: ApiError | null
  loading: boolean
  /** Загружает заново; свой источник нужен, когда повтор отличается от первой загрузки. */
  reload: (source?: () => Promise<T>) => Promise<void>
}

/** Данные страницы. Загружаются при открытии и после каждого перезапуска backend. */
export function useLoaded<T>(load: () => Promise<T>): Loaded<T> {
  const port = useBackendPort()
  const [state, setState] = useState<Omit<Loaded<T>, 'reload'>>({ data: null, error: null, loading: true })

  const reload = useCallback(
    async (source: () => Promise<T> = load) => {
      setState((previous) => ({ ...previous, loading: true }))
      try {
        setState({ data: await source(), error: null, loading: false })
      } catch (error) {
        if (!(error instanceof ApiError)) throw error
        setState((previous) => ({ ...previous, error, loading: false }))
      }
    },
    [load],
  )

  useEffect(() => {
    if (port !== null) void reload()
  }, [port, reload])

  return { ...state, reload }
}
