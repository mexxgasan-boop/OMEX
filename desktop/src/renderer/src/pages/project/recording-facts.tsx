import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { Recording } from '../../api/types'
import { useFormat } from '../../i18n/format'
import { codecName } from '../../recording/codecs'
import { Panel } from '../../ui/panel'

/** Записи, которые OBS пишет частями: Fragmented MP4 и Fragmented MOV. */
const FRAGMENTED: Record<string, string> = { fmp4: 'MP4', fmov: 'MOV' }

/** Всё, что известно о файле записи (раздел 3.3 ТЗ). */
export function RecordingFacts({ recording }: { recording: Recording }) {
  const { t } = useTranslation()
  const format = useFormat()
  const { container, width, height, fps, bit_rate, audio_tracks } = recording
  const fragmented = FRAGMENTED[container]
  return (
    <Panel title={t('recording.title')}>
      <dl className="flex flex-col gap-2 border-t border-line px-5 py-3 text-xs">
        <Fact name={t('recording.file')}>
          <span className="wrap-anywhere select-text">{recording.file_name}</span>
        </Fact>
        <Fact name={t('recording.size')}>{format.bytes(recording.file_size)}</Fact>
        <Fact name={t('recording.duration')}>{format.time(recording.duration_ms)}</Fact>
        <Fact name={t('recording.resolution')}>{`${width}×${height}`}</Fact>
        <Fact name={t('recording.frameRate')}>
          {fps > 0 ? format.number(fps, { maximumFractionDigits: 2 }) : t('common.notAvailable')}
        </Fact>
        <Fact name={t('recording.format')}>
          {fragmented ? t('recording.fragmented', { format: fragmented }) : container.toUpperCase()}
        </Fact>
        <Fact name={t('recording.videoCodec')}>{codecName(recording.video_codec)}</Fact>
        <Fact name={t('recording.bitRate')}>
          {t('recording.megabits', { value: format.number(bit_rate / 1e6, { maximumFractionDigits: 1 }) })}
        </Fact>
        <Fact name={t('recording.audio')}>
          {audio_tracks.length === 0
            ? t('recording.none')
            : audio_tracks.map(({ codec, channels, title, language }, index) => (
                <span key={index} className="block break-words">
                  {[
                    title ?? (audio_tracks.length > 1 && t('recording.track', { number: index + 1 })),
                    codecName(codec),
                    channels > 0 && t('recording.channels', { count: channels }),
                    language,
                  ]
                    .filter(Boolean)
                    .join(', ')}
                </span>
              ))}
        </Fact>
      </dl>
    </Panel>
  )
}

function Fact({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[5.5rem_minmax(0,1fr)] gap-2">
      <dt className="text-muted">{name}</dt>
      <dd>{children}</dd>
    </div>
  )
}
