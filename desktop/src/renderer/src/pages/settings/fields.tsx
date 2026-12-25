import type { SectionName, Settings } from '../../api/types'
import { useTranslation } from 'react-i18next'
import { useFormat } from '../../i18n/format'
import { NumberInput } from '../../ui/number-input'
import { Segmented } from '../../ui/segmented'
import { Select, type Option } from '../../ui/select'
import { Slider } from '../../ui/slider'
import { Switch } from '../../ui/switch'
import { Field } from './field'
import { useSetting } from './use-setting'

/** Имена настроек раздела S, значение которых подходит под тип T. */
type NamesOf<S extends SectionName, T> = {
  [K in keyof Settings[S]]: Settings[S][K] extends T ? K : never
}[keyof Settings[S]]

interface Common<S extends SectionName, T> {
  section: S
  name: NamesOf<S, T>
  label: string
  hint?: string
}

/** Поля ниже отличаются только видом управления: значение, сохранение и ошибки у них общие. */
function useTyped<S extends SectionName, T>(section: S, name: NamesOf<S, T>) {
  return useSetting(section, name) as unknown as {
    value: T
    error: string | null
    save: (next: T) => Promise<void>
    onReset: (() => void) | undefined
  }
}

export function SwitchField<S extends SectionName>({ section, name, ...text }: Common<S, boolean>) {
  const { value, error, save, onReset } = useTyped<S, boolean>(section, name)
  return (
    <Field {...text} error={error} onReset={onReset}>
      {(id) => <Switch labelledBy={id} checked={value} onChange={(next) => void save(next)} />}
    </Field>
  )
}

interface ChoiceProps<S extends SectionName, T extends string | number> extends Common<S, T> {
  options: readonly { value: T; label: string }[]
}

function toStrings(options: readonly { value: string | number; label: string }[]): Option<string>[] {
  return options.map(({ value, label }) => ({ value: String(value), label }))
}

/** Немного вариантов: видны все сразу. */
export function SegmentedField<S extends SectionName, T extends string | number>({
  section,
  name,
  options,
  ...text
}: ChoiceProps<S, T>) {
  const { value, error, save, onReset } = useTyped<S, T>(section, name)
  return (
    <Field {...text} error={error} onReset={onReset}>
      {(id) => (
        <Segmented
          labelledBy={id}
          value={String(value)}
          options={toStrings(options)}
          onChange={(next) => {
            const chosen = options.find((option) => String(option.value) === next)
            if (chosen) void save(chosen.value)
          }}
        />
      )}
    </Field>
  )
}

/** Много вариантов: список раскрывается. */
export function SelectField<S extends SectionName, T extends string>({
  section,
  name,
  options,
  ...text
}: ChoiceProps<S, T>) {
  const { value, error, save, onReset } = useTyped<S, T>(section, name)
  return (
    <Field {...text} error={error} onReset={onReset}>
      {(id) => (
        <Select labelledBy={id} value={value} options={options} onChange={(next) => void save(next)} />
      )}
    </Field>
  )
}

interface SliderFieldProps<S extends SectionName> extends Common<S, number> {
  limits: { min: number; max: number }
  step?: number
  unit?: string
}

export function SliderField<S extends SectionName>({
  section,
  name,
  limits,
  step,
  unit,
  ...text
}: SliderFieldProps<S>) {
  const format = useFormat()
  const { value, error, save, onReset } = useTyped<S, number>(section, name)
  return (
    <Field {...text} error={error} onReset={onReset}>
      {(id) => (
        <Slider
          labelledBy={id}
          value={value}
          {...limits}
          {...(step === undefined ? {} : { step })}
          format={(shown) => (unit ? `${format.number(shown)} ${unit}` : format.number(shown))}
          onCommit={save}
        />
      )}
    </Field>
  )
}

interface NumberFieldProps<S extends SectionName> extends Common<S, number> {
  unit?: string
}

export function NumberField<S extends SectionName>({ section, name, unit, ...text }: NumberFieldProps<S>) {
  const { value, error, save, onReset } = useTyped<S, number>(section, name)
  return (
    <Field {...text} error={error} onReset={onReset}>
      {(id) => <NumberInput labelledBy={id} value={value} {...(unit ? { unit } : {})} onCommit={save} />}
    </Field>
  )
}

interface AutoNumberFieldProps<S extends SectionName> extends Common<S, number | null> {
  unit: string
  /** С какого числа начать, когда пользователь переходит на ручную настройку. */
  initial: number
}

/** Число, которое по умолчанию подбирает программа (null). */
export function AutoNumberField<S extends SectionName>({
  section,
  name,
  unit,
  initial,
  ...text
}: AutoNumberFieldProps<S>) {
  const { t } = useTranslation()
  const { value, error, save, onReset } = useTyped<S, number | null>(section, name)
  return (
    <Field {...text} error={error} onReset={onReset}>
      {(id) => (
        <>
          {value !== null && <NumberInput labelledBy={id} value={value} unit={unit} onCommit={save} />}
          <Segmented
            labelledBy={id}
            value={value === null ? 'auto' : 'manual'}
            options={[
              { value: 'auto', label: t('common.auto') },
              { value: 'manual', label: t('common.manual') },
            ]}
            onChange={(next) => void save(next === 'auto' ? null : initial)}
          />
        </>
      )}
    </Field>
  )
}

/** Значение, которое пока нельзя изменить: единственный вариант или выбор появится позже. */
export function FixedField({ label, value }: { label: string; value: string }) {
  return <Field label={label}>{() => <span className="text-muted">{value}</span>}</Field>
}
