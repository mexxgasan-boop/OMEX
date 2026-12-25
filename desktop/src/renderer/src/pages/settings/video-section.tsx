import { useTranslation } from 'react-i18next'
import { Panel } from '../../ui/panel'
import { AutoNumberField, FixedField, SegmentedField } from './fields'

export function VideoSection() {
  const { t } = useTranslation()
  return (
    <>
      <Panel title={t('settings.video.frame')}>
        <SegmentedField
          section="video"
          name="resolution"
          label={t('settings.video.resolution')}
          hint={t('settings.video.resolutionHint')}
          options={[
            { value: '1080x1920', label: '1080 × 1920' },
            { value: '720x1280', label: '720 × 1280' },
          ]}
        />
        <SegmentedField
          section="video"
          name="fps"
          label={t('settings.video.fps')}
          options={[
            { value: 30, label: '30' },
            { value: 60, label: '60' },
          ]}
        />
      </Panel>
      <Panel title={t('settings.video.file')}>
        <FixedField label={t('settings.video.container')} value="MP4" />
        <FixedField label={t('settings.video.codec')} value="H.264" />
        <SegmentedField
          section="video"
          name="quality"
          label={t('settings.video.quality')}
          options={(['standard', 'high', 'max'] as const).map((value) => ({
            value,
            label: t(`settings.video.qualityOption.${value}`),
          }))}
        />
        <AutoNumberField
          section="video"
          name="bitrate_mbps"
          label={t('settings.video.bitrate')}
          hint={t('settings.video.bitrateHint')}
          unit={t('settings.unit.megabits')}
          initial={16}
        />
      </Panel>
      <Panel title={t('settings.video.encoding')}>
        <SegmentedField
          section="video"
          name="encoder"
          label={t('settings.video.encoder')}
          hint={t('settings.video.encoderHint')}
          options={(['auto', 'nvenc', 'cpu'] as const).map((value) => ({
            value,
            label: t(`settings.video.encoderOption.${value}`),
          }))}
        />
        <SegmentedField
          section="video"
          name="export_mode"
          label={t('settings.video.exportMode')}
          options={(['fast', 'balanced', 'best'] as const).map((value) => ({
            value,
            label: t(`settings.video.exportModeOption.${value}`),
          }))}
        />
      </Panel>
    </>
  )
}
