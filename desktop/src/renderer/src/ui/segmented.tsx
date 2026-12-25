import { RadioGroup } from 'radix-ui'
import type { Option } from './select'

interface SegmentedProps<T extends string> {
  labelledBy: string
  value: T
  options: readonly Option<T>[]
  onChange: (value: T) => void
}

/** Выбор одного из немногих вариантов, которые видны сразу. */
export function Segmented<T extends string>({ labelledBy, value, options, onChange }: SegmentedProps<T>) {
  return (
    <RadioGroup.Root
      aria-labelledby={labelledBy}
      value={value}
      onValueChange={(next) => onChange(next as T)}
      orientation="horizontal"
      className="flex shrink-0 gap-0.5 rounded-lg border border-line-strong bg-canvas p-0.5"
    >
      {options.map((option) => (
        <RadioGroup.Item
          key={option.value}
          value={option.value}
          className="h-7 rounded-md px-3 whitespace-nowrap text-muted transition-colors hover:text-ink data-[state=checked]:bg-line-strong data-[state=checked]:font-medium data-[state=checked]:text-ink"
        >
          {option.label}
        </RadioGroup.Item>
      ))}
    </RadioGroup.Root>
  )
}
