import { useEffect, useRef, useState, type RefObject, type VideoHTMLAttributes } from 'react'
import { contentUrl } from '../api/client'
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
/** Конец дорожек и длительность записи расходятся на доли секунды. */
const END_MS = 2_000
/** Конец копии — это последний целый кадр, а место после него уже испорчено. */
const STEP_OVER_MS = 500
/** Экран подтверждает кадр за одно-два обновления, занятый компьютер — позже. */
const RESEND_MS = 500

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

/**
 * Пока экран не подтвердил прежний кадр, новый Chromium отбрасывает, а на паузе сам его уже не повторяет:
 * время новое, картинка старая. Каждая подписка на кадры заставляет его отправить текущий кадр ещё раз.
 */
function resendFrame(element: HTMLVideoElement): void {
  const until = performance.now() + RESEND_MS
  const again = () => {
    element.requestVideoFrameCallback(() => undefined)
    if (performance.now() < until) requestAnimationFrame(again)
  }
  again()
}

/** Просмотр записи проекта. Меняется порт или проект — нужен новый экземпляр: место он запоминает сам. */
export function usePlayer(project: Project, port: number): Player {
  const { id, recording } = project
  const lastMs = recording.duration_ms
  /** Последнее место, с которого есть что показать: копия, начатая после последнего кадра, пуста. */
  const lastStart = (kind: Source['kind']) => Math.max(0, lastMs - (kind === 'copy' ? END_MS : 1))
  const videoRef = useRef<HTMLVideoElement>(null)
  const [startMs] = useState(() => {
    const saved = readPosition(id)
    return saved < lastMs ? Math.min(saved, lastStart(recording.playable ? 'file' : 'copy')) : 0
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
  const latestMs = useRef(startMs)

  const url =
    source.kind === 'file'
      ? `${contentUrl(port, project, 'video')}#t=${startMs / 1000}`
      : `${contentUrl(port, project, 'preview')}&start=${source.fromMs / 1000}`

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

  useEffect(() => () => clearTimeout(nextCopy.current), [])

  function moveTo(ms: number) {
    latestMs.current = ms
    setPositionMs(ms)
    savePosition(id, ms)
  }

  function startCopy(ms: number) {
    const fromMs = Math.min(ms, lastStart('copy'))
    moveTo(fromMs)
    setBusy(true)
    setSource({ kind: 'copy', fromMs })
  }

  function seek(ms: number) {
    const target = Math.round(Math.min(Math.max(ms, 0), lastStart(source.kind)))
    // Запись уже у самого конца: вперёд некуда, а назад зритель не просил.
    if (target < positionMs && positionMs < ms) return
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
      // Повреждённая копия кончается раньше записи: тогда продолжаем сразу за тем местом, где она оборвалась.
      seek(lastMs - positionMs < END_MS ? 0 : positionMs + STEP_OVER_MS)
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
    onSeeked: ({ currentTarget }) => {
      setBusy(false)
      resendFrame(currentTarget)
    },
    onCanPlay: () => setBusy(false),
    onPlaying: () => setBusy(false),
    onEnded: () => {
      const at = latestMs.current
      const hole = recording.damage.find(({ start_ms, end_ms }) => at >= start_ms - END_MS && at < end_ms)
      if (source.kind === 'copy' && hole && hole.end_ms < lastMs - END_MS) {
        // На испорченной части FFmpeg обрывает копию, хотя дальше запись цела. Новая начнётся после неё.
        seek(at + STEP_OVER_MS)
        return
      }
      setWanted(false)
      setBusy(false)
      latestMs.current = 0
      forgetPosition(id)
    },
  }

  return { videoRef, props, positionMs, playing, busy, broken, toggle, seek, retry }
}
