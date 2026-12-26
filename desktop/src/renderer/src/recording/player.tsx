import { clsx } from 'clsx'
import { LoaderCircle, Maximize, Minimize, Pause, Play, Volume2, VolumeX } from 'lucide-react'
import { Slider } from 'radix-ui'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { Recording } from '../api/types'
import { useFormat } from '../i18n/format'
import { Button, IconButton } from '../ui/button'
import type { Player as Controls } from './use-player'
import { useVolume } from './use-volume'

const STEP_MS = 5_000

/** Просмотр записи: картинка, шкала времени и кнопки. Клавиши работают на всей странице. */
export function Player({ recording, player }: { recording: Recording; player: Controls }) {
  const { t } = useTranslation()
  const format = useFormat()
  const frame = useRef<HTMLDivElement>(null)
  const { videoRef, props, positionMs, playing, busy, broken, toggle, seek, retry } = player
  const { volume, muted, setVolume, setMuted } = useVolume(videoRef)
  const [fullscreen, setFullscreen] = useState(false)

  function toggleFullscreen() {
    if (fullscreen) void document.exitFullscreen()
    else void frame.current?.requestFullscreen()
  }

  const onKey = useEffectEvent((event: KeyboardEvent) => {
    const target = event.target as Element
    if (event.ctrlKey || event.altKey || event.metaKey) return
    if (target.closest('input, [role=dialog], [role=alertdialog], [data-own-keys]')) return
    if (event.code === 'Space' && target.closest('button, a')) return
    const action = {
      Space: toggle,
      ArrowLeft: () => seek(positionMs - STEP_MS),
      ArrowRight: () => seek(positionMs + STEP_MS),
      KeyM: () => setMuted(!muted),
      KeyF: toggleFullscreen,
      ...(fullscreen && { Escape: toggleFullscreen }),
    }[event.code]
    if (!action) return
    // Иначе ползунок, на котором остался фокус, сдвинулся бы ещё раз сам.
    event.preventDefault()
    event.stopPropagation()
    action()
  })

  useEffect(() => {
    const listener = (event: KeyboardEvent) => onKey(event)
    const onFullscreen = () => setFullscreen(document.fullscreenElement !== null)
    window.addEventListener('keydown', listener, { capture: true })
    document.addEventListener('fullscreenchange', onFullscreen)
    return () => {
      window.removeEventListener('keydown', listener, { capture: true })
      document.removeEventListener('fullscreenchange', onFullscreen)
    }
  }, [])

  return (
    <div
      ref={frame}
      className={clsx(
        'flex flex-col overflow-hidden bg-panel',
        !fullscreen && 'rounded-xl border border-line',
      )}
    >
      <div
        className={clsx(
          'relative flex items-center justify-center bg-canvas',
          fullscreen ? 'min-h-0 flex-1' : 'aspect-video',
        )}
      >
        <video
          ref={videoRef}
          {...props}
          onClick={toggle}
          onDoubleClick={toggleFullscreen}
          className="size-full"
          data-testid="video"
        />
        {busy && !broken && (
          <LoaderCircle
            className="pointer-events-none absolute size-8 animate-spin text-white"
            role="status"
            aria-label={t('player.loading')}
          />
        )}
        {broken && (
          <div
            role="alert"
            className="absolute inset-0 flex flex-col items-center justify-center gap-4 bg-canvas p-6"
          >
            <p className="max-w-md text-center">{t('player.broken')}</p>
            <Button onClick={retry}>{t('common.retry')}</Button>
          </div>
        )}
      </div>
      {/* Щелчок мышью не забирает фокус: иначе пробел нажимал бы последнюю кнопку вместо паузы. */}
      <div className="flex flex-col gap-1 px-3 pt-2 pb-2" onMouseDown={(event) => event.preventDefault()}>
        <Timeline recording={recording} positionMs={positionMs} onSeek={seek} />
        <div className="flex items-center gap-1">
          <IconButton
            icon={playing ? Pause : Play}
            label={playing ? t('player.pause') : t('player.play')}
            onClick={toggle}
          />
          <span className="ml-1 text-xs tabular-nums" data-testid="position">
            {format.time(positionMs)}{' '}
            <span className="text-faint">/ {format.time(recording.duration_ms)}</span>
          </span>
          <span className="flex-1" />
          <IconButton
            icon={muted ? VolumeX : Volume2}
            label={muted ? t('player.unmute') : t('player.mute')}
            onClick={() => setMuted(!muted)}
          />
          <Slider.Root
            value={[muted ? 0 : volume]}
            onValueChange={([next]) => next !== undefined && setVolume(next)}
            max={1}
            step={0.05}
            data-own-keys
            className="relative flex h-5 w-20 touch-none items-center"
          >
            <Slider.Track className="relative h-1 flex-1 rounded-full bg-line-strong">
              <Slider.Range className="absolute h-full rounded-full bg-muted" />
            </Slider.Track>
            <Slider.Thumb aria-label={t('player.volume')} className="block size-3 rounded-full bg-white" />
          </Slider.Root>
          <IconButton
            icon={fullscreen ? Minimize : Maximize}
            label={fullscreen ? t('player.exitFullscreen') : t('player.fullscreen')}
            onClick={toggleFullscreen}
            className="ml-1"
          />
        </div>
      </div>
    </div>
  )
}

interface TimelineProps {
  recording: Recording
  positionMs: number
  onSeek: (ms: number) => void
}

function Timeline({ recording, positionMs, onSeek }: TimelineProps) {
  const { t } = useTranslation()
  const format = useFormat()
  const { duration_ms, damage } = recording
  // Пока ползунок тянут, запись его не двигает.
  const [draft, setDraft] = useState<number | null>(null)
  /** Время под курсором: у многочасовой записи один пиксель — это десятки секунд. */
  const [hovered, setHovered] = useState<number | null>(null)
  const shown = Math.min(draft ?? positionMs, duration_ms)
  const share = (ms: number) => `${(ms / duration_ms) * 100}%`
  return (
    <Slider.Root
      value={[shown]}
      max={duration_ms}
      step={100}
      onValueChange={([next]) => setDraft(next ?? null)}
      onValueCommit={([next]) => {
        setDraft(null)
        if (next !== undefined) onSeek(next)
      }}
      onPointerMove={({ clientX, currentTarget }) => {
        const { left, width } = currentTarget.getBoundingClientRect()
        setHovered(Math.min(Math.max((clientX - left) / width, 0), 1) * duration_ms)
      }}
      onPointerLeave={() => setHovered(null)}
      className="relative flex h-5 w-full cursor-pointer touch-none items-center"
    >
      <Slider.Track className="relative h-1.5 flex-1 overflow-hidden rounded-full bg-line-strong">
        <Slider.Range className="absolute h-full bg-accent-hover" />
        {damage.map(({ start_ms, end_ms }) => (
          <span
            key={start_ms}
            className="absolute h-full min-w-1 bg-critical"
            style={{ left: share(start_ms), width: share(end_ms - start_ms) }}
          />
        ))}
      </Slider.Track>
      <Slider.Thumb
        aria-label={t('player.position')}
        aria-valuetext={format.time(shown)}
        className="block size-3.5 rounded-full bg-white shadow-sm shadow-canvas"
      />
      {hovered !== null && (
        <span
          aria-hidden
          className="pointer-events-none absolute bottom-full mb-1.5 -translate-x-1/2 rounded bg-raised px-1.5 py-0.5 text-2xs tabular-nums"
          style={{ left: share(hovered) }}
        >
          {format.time(hovered)}
        </span>
      )}
    </Slider.Root>
  )
}
