import { useEffect, useState, type RefObject } from 'react'

const KEY = 'volume'

interface Volume {
  volume: number
  muted: boolean
}

/** Громкость просмотра. Запоминается: в следующий раз звук не окажется неожиданно громким. */
export function useVolume(videoRef: RefObject<HTMLVideoElement | null>) {
  const [state, setState] = useState(read)
  const { volume, muted } = state

  useEffect(() => {
    localStorage.setItem(KEY, JSON.stringify({ volume, muted }))
    if (!videoRef.current) return
    videoRef.current.volume = volume
    videoRef.current.muted = muted
  }, [videoRef, volume, muted])

  return {
    volume,
    muted,
    setVolume: (next: number) => setState({ volume: next, muted: next === 0 }),
    setMuted: (next: boolean) => setState({ volume: volume || 1, muted: next }),
  }
}

function read(): Volume {
  try {
    const { volume, muted } = JSON.parse(localStorage.getItem(KEY) ?? '') as Volume
    if (volume >= 0 && volume <= 1) return { volume, muted }
  } catch {
    // Первый запуск: сохранённой громкости ещё нет.
  }
  return { volume: 1, muted: false }
}
