import { Check, ChevronDown } from 'lucide-react'
import { Select as Radix } from 'radix-ui'

export interface Option<T extends string> {
  value: T
  label: string
}

interface SelectProps<T extends string> {
  labelledBy: string
  value: T
  options: readonly Option<T>[]
  onChange: (value: T) => void
}

export function Select<T extends string>({ labelledBy, value, options, onChange }: SelectProps<T>) {
  return (
    <Radix.Root value={value} onValueChange={(next) => onChange(next as T)}>
      <Radix.Trigger
        aria-labelledby={labelledBy}
        className="flex h-8 w-64 items-center justify-between gap-2 rounded-lg border border-line-strong bg-raised px-3 text-left hover:border-faint"
      >
        <span className="truncate">
          <Radix.Value />
        </span>
        <Radix.Icon>
          <ChevronDown className="size-4 text-faint" aria-hidden />
        </Radix.Icon>
      </Radix.Trigger>
      <Radix.Portal>
        <Radix.Content
          position="popper"
          sideOffset={4}
          className="z-50 w-(--radix-select-trigger-width) animate-fade overflow-hidden rounded-lg border border-line-strong bg-raised p-1 shadow-xl shadow-canvas"
        >
          <Radix.Viewport>
            {options.map((option) => (
              <Radix.Item
                key={option.value}
                value={option.value}
                className="flex h-8 cursor-pointer items-center justify-between gap-2 rounded-md px-2 outline-none data-highlighted:bg-accent-soft"
              >
                <Radix.ItemText>{option.label}</Radix.ItemText>
                <Radix.ItemIndicator>
                  <Check className="size-4 text-accent-ink" aria-hidden />
                </Radix.ItemIndicator>
              </Radix.Item>
            ))}
          </Radix.Viewport>
        </Radix.Content>
      </Radix.Portal>
    </Radix.Root>
  )
}
