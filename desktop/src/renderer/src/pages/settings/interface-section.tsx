import { useTranslation } from 'react-i18next'
import { Panel } from '../../ui/panel'
import { SegmentedField } from './fields'

export function InterfaceSection() {
  const { t } = useTranslation()
  return (
    <Panel title={t('settings.interface.appearance')}>
      <SegmentedField
        section="interface"
        name="language"
        label={t('settings.interface.language')}
        options={(['ru', 'en'] as const).map((value) => ({
          value,
          label: t(`settings.interface.languageOption.${value}`),
        }))}
      />
    </Panel>
  )
}
