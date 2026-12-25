import { useTranslation } from 'react-i18next'
import { LIMITS } from '../../api/limits'
import { Panel } from '../../ui/panel'
import { AutoNumberField, SegmentedField, SelectField, SliderField, SwitchField } from './fields'

const JOBS = [1, 2, 3, 4].map((value) => ({ value, label: String(value) }))
const PRESETS = ['p1', 'p2', 'p3', 'p4', 'p5', 'p6', 'p7'] as const

export function PerformanceSection() {
  const { t } = useTranslation()
  return (
    <>
      <Panel title={t('settings.performance.resources')}>
        <SwitchField
          section="performance"
          name="low_resource_mode"
          label={t('settings.performance.lowResource')}
          hint={t('settings.performance.lowResourceHint')}
        />
        <SliderField
          section="performance"
          name="cpu_limit_percent"
          label={t('settings.performance.cpuLimit')}
          limits={LIMITS.performance.cpu_limit_percent}
          step={5}
          unit="%"
        />
        <AutoNumberField
          section="performance"
          name="max_memory_gb"
          label={t('settings.performance.memory')}
          hint={t('settings.performance.memoryHint')}
          unit={t('settings.unit.gigabytes')}
          initial={8}
        />
        <SegmentedField
          section="performance"
          name="max_parallel_jobs"
          label={t('settings.performance.parallelJobs')}
          options={JOBS}
        />
      </Panel>
      <Panel title={t('settings.diagnostics.graphics')}>
        <SwitchField
          section="performance"
          name="use_gpu"
          label={t('settings.performance.useGpu')}
          hint={t('settings.performance.useGpuHint')}
        />
        <SelectField
          section="performance"
          name="nvenc_preset"
          label={t('settings.performance.nvencPreset')}
          options={PRESETS.map((value) => ({
            value,
            label: t(`settings.performance.nvencPresetOption.${value}`),
          }))}
        />
      </Panel>
    </>
  )
}
