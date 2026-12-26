import { useTranslation } from 'react-i18next'
import type { Recording } from '../api/types'
import { useFormat } from '../i18n/format'
import { codecName } from './codecs'

/** Главное о файле записи одной строкой. */
export function RecordingSummary({ recording }: { recording: Recording }) {
  const { t } = useTranslation()
  const format = useFormat()
  const { file_name, file_size, width, height, fps, video_codec, audio_tracks } = recording
  const [sound] = audio_tracks
  const facts = [
    format.bytes(file_size),
    `${width}×${height}`,
    fps > 0 && t('recording.fps', { value: format.number(fps, { maximumFractionDigits: 2 }) }),
    codecName(video_codec),
    sound ? codecName(sound.codec) : t('recording.noSound'),
  ]
  return (
    <p className="flex min-w-0 gap-1 text-xs text-muted">
      <span className="truncate" title={recording.path}>
        {file_name}
      </span>
      <span className="shrink-0">· {facts.filter(Boolean).join(' · ')}</span>
    </p>
  )
}
