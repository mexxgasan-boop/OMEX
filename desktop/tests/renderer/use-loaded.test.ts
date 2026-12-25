import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { ApiError } from '../../src/renderer/src/api/client'
import { useBackend } from '../../src/renderer/src/state/backend'
import { useLoaded } from '../../src/renderer/src/state/use-loaded'
import { resetStores } from './support'

const setPort = (port: number) =>
  act(() => useBackend.setState({ state: { phase: 'ready', port, version: '0.1.0' } }))

beforeEach(resetStores)

it('ждёт запуска backend и загружает заново после каждого перезапуска', async () => {
  let version = 0
  const load = vi.fn(() => Promise.resolve(++version))
  const { result } = renderHook(() => useLoaded(load))
  expect(load).not.toHaveBeenCalled()

  setPort(5000)
  await waitFor(() => expect(result.current).toMatchObject({ data: 1, loading: false }))
  setPort(6000)
  await waitFor(() => expect(result.current.data).toBe(2))
})

it('при неудаче сохраняет прежние данные рядом с ошибкой', async () => {
  const refusal = new ApiError({ code: 'internal_error', message: '', details: {}, fields: [] })
  const load = vi.fn(() => Promise.resolve('прежнее')).mockName('load')
  const { result } = renderHook(() => useLoaded(load))
  setPort(5000)
  await waitFor(() => expect(result.current.data).toBe('прежнее'))

  await act(() => result.current.reload(() => Promise.reject(refusal)))
  expect(result.current).toMatchObject({ data: 'прежнее', error: refusal, loading: false })
})
