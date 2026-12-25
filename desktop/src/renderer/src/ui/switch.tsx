import { Switch as Radix } from 'radix-ui'

interface SwitchProps {
  labelledBy: string
  checked: boolean
  onChange: (checked: boolean) => void
}

export function Switch({ labelledBy, checked, onChange }: SwitchProps) {
  return (
    <Radix.Root
      aria-labelledby={labelledBy}
      checked={checked}
      onCheckedChange={onChange}
      className="h-5 w-9 shrink-0 rounded-full bg-line-strong p-0.5 transition-colors data-[state=checked]:bg-accent"
    >
      <Radix.Thumb className="block size-4 rounded-full bg-white transition-transform data-[state=checked]:translate-x-4" />
    </Radix.Root>
  )
}
