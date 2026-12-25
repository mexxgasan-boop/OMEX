import { clsx } from 'clsx'
import { RadioGroup } from 'radix-ui'
import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { LIMITS } from '../../api/limits'
import type { Settings } from '../../api/types'
import { Panel } from '../../ui/panel'
import { FixedField, NumberField, SliderField, SwitchField } from './fields'
import { useSetting, useSettingsView } from './use-setting'

export function LiveSection() {
  const { t } = useTranslation()
  const { live } = useSettingsView().values
  const seconds = t('settings.unit.seconds')
  return (
    <>
      <Panel title={t('settings.live.automation')}>
        <SwitchField section="live" name="autostart" label={t('settings.live.autostart')} />
        <Automation />
      </Panel>
      <Panel
        title={t('settings.live.timing')}
        hint={t('settings.live.length', { seconds: live.pre_event_seconds + live.post_event_seconds })}
      >
        <NumberField
          section="live"
          name="buffer_seconds"
          label={t('settings.live.buffer')}
          hint={t('settings.live.bufferHint')}
          unit={seconds}
        />
        <NumberField
          section="live"
          name="pre_event_seconds"
          label={t('settings.live.before')}
          unit={seconds}
        />
        <NumberField
          section="live"
          name="post_event_seconds"
          label={t('settings.live.after')}
          unit={seconds}
        />
        <SliderField
          section="live"
          name="score_threshold"
          label={t('settings.live.scoreThreshold')}
          limits={LIMITS.live.score_threshold}
        />
      </Panel>
      <Panel title={t('settings.live.chat')}>
        <NumberField section="live" name="chat_min_messages" label={t('settings.live.minMessages')} />
        <NumberField section="live" name="chat_min_users" label={t('settings.live.minUsers')} />
        <NumberField
          section="live"
          name="chat_window_seconds"
          label={t('settings.live.window')}
          unit={seconds}
        />
      </Panel>
      <Panel title={t('settings.live.sources')}>
        <FixedField label={t('settings.live.videoSource')} value={t('settings.live.sourceLater')} />
        <FixedField label={t('settings.live.audioSource')} value={t('settings.live.sourceLater')} />
      </Panel>
    </>
  )
}

type Mode = Settings['live']['automation']
const MODES: readonly Mode[] = ['detect_only', 'create', 'create_and_style']

/** Режимы A, B и C из раздела 14.4 ТЗ. */
function Automation() {
  const { t } = useTranslation()
  const prefix = useId()
  const { value, error, save } = useSetting('live', 'automation')
  return (
    <div className="border-t border-line p-3">
      <RadioGroup.Root
        aria-label={t('settings.live.automation')}
        value={value}
        onValueChange={(next) => void save(next as Mode)}
        className="grid grid-cols-3 gap-2"
      >
        {MODES.map((mode) => (
          <RadioGroup.Item
            key={mode}
            value={mode}
            aria-labelledby={`${prefix}-${mode}`}
            className={clsx(
              'flex flex-col rounded-lg border p-3 text-left transition-colors',
              mode === value
                ? 'border-accent-hover bg-accent-soft'
                : 'border-line hover:border-line-strong hover:bg-raised',
            )}
          >
            <p id={`${prefix}-${mode}`} className="font-medium">
              {t(`settings.live.automationOption.${mode}.name`)}
            </p>
            <p className="mt-0.5 text-xs text-muted">{t(`settings.live.automationOption.${mode}.hint`)}</p>
          </RadioGroup.Item>
        ))}
      </RadioGroup.Root>
      {error && (
        <p role="alert" className="mt-2 text-xs text-critical">
          {error}
        </p>
      )}
    </div>
  )
}
