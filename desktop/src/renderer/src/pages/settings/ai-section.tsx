import { useTranslation } from 'react-i18next'
import { LIMITS } from '../../api/limits'
import type { SignalWeights } from '../../api/types'
import { useFormat } from '../../i18n/format'
import { useSettings } from '../../state/settings'
import { Panel } from '../../ui/panel'
import { Slider } from '../../ui/slider'
import { StageBadge } from '../../ui/stage-badge'
import { Field } from './field'
import { SelectField, SliderField } from './fields'
import { useAttempt, useSettingsView } from './use-setting'

const SPEECH_MODELS = ['auto', 'base', 'small', 'medium', 'large-v3-turbo'] as const
const SIGNALS = ['laughter', 'streamer_reaction', 'chat', 'speech', 'visual', 'other_audio'] as const

export function AiSection() {
  const { t } = useTranslation()
  const seconds = t('settings.unit.seconds')
  return (
    <>
      <Panel
        title={t('settings.ai.models')}
        hint={t('settings.ai.modelsHint')}
        aside={<StageBadge stage={3} />}
      >
        {null}
      </Panel>
      <Panel title={t('settings.ai.speech')}>
        <SelectField
          section="ai"
          name="speech_model"
          label={t('settings.ai.speechModel')}
          hint={t('settings.ai.speechModelHint')}
          options={SPEECH_MODELS.map((value) => ({
            value,
            label: t(`settings.ai.speechModelOption.${value}`),
          }))}
        />
        <SelectField
          section="ai"
          name="speech_language"
          label={t('settings.ai.speechLanguage')}
          options={(['auto', 'ru', 'en'] as const).map((value) => ({
            value,
            label: t(`settings.ai.speechLanguageOption.${value}`),
          }))}
        />
      </Panel>
      <Panel title={t('settings.ai.detection')}>
        <SliderField
          section="ai"
          name="laughter_sensitivity"
          label={t('settings.ai.laughterSensitivity')}
          hint={t('settings.ai.sensitivityHint')}
          limits={LIMITS.ai.laughter_sensitivity}
        />
        <SliderField
          section="ai"
          name="visual_sensitivity"
          label={t('settings.ai.visualSensitivity')}
          hint={t('settings.ai.sensitivityHint')}
          limits={LIMITS.ai.visual_sensitivity}
        />
        <SliderField
          section="ai"
          name="min_clip_score"
          label={t('settings.ai.minScore')}
          hint={t('settings.ai.minScoreHint')}
          limits={LIMITS.ai.min_clip_score}
        />
        <SliderField
          section="ai"
          name="min_event_seconds"
          label={t('settings.ai.minEvent')}
          limits={LIMITS.ai.min_event_seconds}
          step={0.1}
          unit={seconds}
        />
        <SliderField
          section="ai"
          name="merge_window_seconds"
          label={t('settings.ai.mergeWindow')}
          hint={t('settings.ai.mergeWindowHint')}
          limits={LIMITS.ai.merge_window_seconds}
          unit={seconds}
        />
      </Panel>
      <Weights />
    </>
  )
}

function Weights() {
  const { t } = useTranslation()
  const { values } = useSettingsView()
  const { weights } = values.ai
  const total = Object.values(weights).reduce((sum, weight) => sum + weight, 0)
  return (
    <Panel title={t('settings.ai.weights')} hint={t('settings.ai.weightsHint')}>
      {SIGNALS.map((signal) => (
        <WeightField key={signal} signal={signal} total={total} />
      ))}
    </Panel>
  )
}

function WeightField({ signal, total }: { signal: keyof SignalWeights; total: number }) {
  const { t } = useTranslation()
  const format = useFormat()
  const { values, defaults } = useSettingsView()
  const { error, attempt } = useAttempt()
  const value = values.ai.weights[signal]
  const standard = defaults.ai.weights[signal]
  const save = (next: number) =>
    attempt(() => useSettings.getState().change('ai', { weights: { [signal]: next } }))
  return (
    <Field
      label={t(`settings.ai.weight.${signal}`)}
      hint={t('settings.ai.share', { percent: Math.round((value / total) * 100) })}
      error={error}
      onReset={value === standard ? undefined : () => void save(standard)}
    >
      {(id) => (
        <Slider labelledBy={id} value={value} min={0} max={100} format={format.number} onCommit={save} />
      )}
    </Field>
  )
}
