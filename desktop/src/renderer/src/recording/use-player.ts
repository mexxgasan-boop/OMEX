import { useEffect, useRef, useState, type RefObject, type VideoHTMLAttributes } from 'react'
import { projectUrl } from '../api/client'
import type { Project } from '../api/types'
import { loadProjects } from '../state/projects'
import { forgetPosition, readPosition, savePosition } from '../state/positions'

/**
 * Сам файл или его лёгкая копия, которую FFmpeg готовит на лету с нужного места. Перемотать копию нельзя:
 * для другого места запрашивается новая, поэтому её собственное время всегда идёт с нуля.
 */
type Source = { kind: 'file' } | { kind: 'copy'; fromMs: number }

/** Перемотка клавишами приходит часто, а каждая новая копия — это запуск FFmpeg. */
const COPY_DELAY_MS = 250
const SAVE_EVERY_MS = 5_000
/** Конец дорожек и длительность записи расходятся на доли секунды. */
const END_MS = 2_000

export interface Player {
  videoRef: RefObject<HTMLVideoElement | null>
  /** Всё, кроме адреса: его ставит сам usePlayer. */
  props: VideoHTMLAttributes<HTMLVideoElement>
  positionMs: number
  playing: boolean
  /** Кадр ещё готовится. */
  busy: boolean
  /** Это место записи не показать ни одним из способов. */
  broken: boolean
  toggle: () => void
  seek: (ms: number) => void
  retry: () => void
}

/** Просмотр записи проекта. Меняется порт или проект — нужен новый экземпляр: место он запоминает сам. */
export function usePlayer({ id, recording }: Project, port: number): Player {
  const lastMs = recording.duration_ms
  const videoRef = useRef<HTMLVideoElement>(null)
  const [startMs] = useState(() => {
    const saved = readPosition(id)
    return saved < lastMs ? saved : 0
  })
  const [source, setSource] = useState<Source>(() =>
    recording.playable ? { kind: 'file' } : { kind: 'copy', fromMs: startMs },
  )
  const [positionMs, setPositionMs] = useState(startMs)
  /** Чего хочет зритель. Новая копия начинает играть сама, если до перемотки запись играла. */
  const [wanted, setWanted] = useState(false)
  const [playing, setPlaying] = useState(false)
  const [busy, setBusy] = useState(true)
  const [broken, setBroken] = useState(false)
  const nextCopy = useRef<ReturnType<typeof setTimeout>>(undefined)
  const savedMs = useRef(startMs)
  const latestMs = useRef(startMs)

  const url =
    source.kind === 'file'
      ? `${projectUrl(port, id, 'video')}#t=${startMs / 1000}`
      : `${projectUrl(port, id, 'preview')}?start=${source.fromMs / 1000}`

  useEffect(() => {
    const element = videoRef.current
    if (!element) return
    element.src = url
    return () => {
      // Иначе соединение, а с ним и FFmpeg, закрылись бы, только когда браузер соберёт мусор.
      element.removeAttribute('src')
      element.load()
    }
  }, [url])

  useEffect(
    () => () => {
      clearTimeout(nextCopy.current)
      if (latestMs.current > 0) savePosition(id, latestMs.current)
    },
    [id],
  )

  function moveTo(ms: number) {
    latestMs.current = ms
    setPositionMs(ms)
    if (Math.abs(ms - savedMs.current) < SAVE_EVERY_MS) return
    savedMs.current = ms
    savePosition(id, ms)
  }

  function startCopy(fromMs: number) {
    setBusy(true)
    setSource({ kind: 'copy', fromMs })
  }

  function seek(ms: number) {
    const target = Math.round(Math.min(Math.max(ms, 0), Math.max(0, lastMs - 1)))
    moveTo(target)
    setBroken(false)
    if (source.kind === 'file' && videoRef.current) {
      videoRef.current.currentTime = target / 1000
      return
    }
    setBusy(true)
    clearTimeout(nextCopy.current)
    nextCopy.current = setTimeout(() => {
      nextCopy.current = undefined
      // Тот же адрес окно не запросило бы ещё раз.
      if (source.kind === 'copy' && source.fromMs === target) videoRef.current?.load()
      else startCopy(target)
    }, COPY_DELAY_MS)
  }

  function toggle() {
    const element = videoRef.current
    if (!element || broken) return
    const play = !wanted
    setWanted(play)
    if (!play) {
      element.pause()
      return
    }
    if (element.ended) {
      // Повреждённая копия кончается раньше записи: тогда продолжаем с того места, где она оборвалась.
      seek(lastMs - positionMs < END_MS ? 0 : positionMs)
      if (source.kind === 'copy') return
    }
    // Отказ означает, что источник сменился раньше, чем начал играть: новый начнёт сам.
    element.play().catch(() => undefined)
  }

  function retry() {
    setBroken(false)
    setBusy(true)
    videoRef.current?.load()
  }

  /** Время внутри источника переводит во время записи. */
  const inRecording = (element: HTMLVideoElement) =>
    Math.min((source.kind === 'copy' ? source.fromMs : 0) + element.currentTime * 1000, lastMs)

  const props: VideoHTMLAttributes<HTMLVideoElement> = {
    preload: 'auto',
    autoPlay: wanted,
    onLoadedMetadata: ({ currentTarget }) => {
      // Звук есть, а картинки нет: этот кодек окно без подходящей видеокарты не показывает.
      if (source.kind === 'file' && currentTarget.videoWidth === 0) startCopy(latestMs.current)
    },
    onError: () => {
      if (source.kind === 'file') {
        startCopy(latestMs.current)
        return
      }
      setBroken(true)
      setBusy(false)
      setWanted(false)
      // Возможно, файл только что исчез: тогда страница скажет об этом сама.
      void loadProjects()
    },
    onTimeUpdate: ({ currentTarget }) => {
      if (nextCopy.current === undefined && !currentTarget.seeking) moveTo(inRecording(currentTarget))
    },
    onPlay: () => setPlaying(true),
    onPause: () => setPlaying(false),
    onWaiting: () => setBusy(true),
    onSeeking: () => setBusy(true),
    onSeeked: () => setBusy(false),
    onCanPlay: () => setBusy(false),
    onPlaying: () => setBusy(false),
    onEnded: () => {
      setWanted(false)
      setBusy(false)
      latestMs.current = 0
      forgetPosition(id)
    },
  }

  return { videoRef, props, positionMs, playing, busy, broken, toggle, seek, retry }
}
