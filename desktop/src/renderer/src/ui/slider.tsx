import { Slider as Radix } from 'radix-ui'
import { useState } from 'react'

interface SliderProps {
  labelledBy: string
  value: number
  min: number
  max: number
  step?: number
  format: (value: number) => string
  /** Вызывается, когда ползунок отпустили, а не на каждый пиксель. */
  onCommit: (value: number) => Promise<void>
}

export function Slider({ labelledBy, value, min, max, step = 1, format, onCommit }: SliderProps) {
  // Черновое значение живёт, пока ползунок тянут и пока сохраняется результат: иначе он отскочил бы назад.
  const [draft, setDraft] = useState<number | null>(null)
  const shown = draft ?? value

  return (
    <div className="flex w-64 items-center gap-3">
      <Radix.Root
        value={[shown]}
        min={min}
        max={max}
        step={step}
        onValueChange={([next]) => setDraft(next ?? null)}
        onValueCommit={([next]) => {
          if (next === undefined || next === value) {
            setDraft(null)
            return
          }
          void onCommit(next).finally(() => setDraft((current) => (current === next ? null : current)))
        }}
        className="relative flex h-5 flex-1 touch-none items-center"
      >
        <Radix.Track className="relative h-1 flex-1 rounded-full bg-line-strong">
          <Radix.Range className="absolute h-full rounded-full bg-accent-hover" />
        </Radix.Track>
        <Radix.Thumb
          aria-labelledby={labelledBy}
          aria-valuetext={format(shown)}
          className="block size-4 rounded-full bg-white shadow-sm shadow-canvas"
        />
      </Radix.Root>
      <output className="w-16 text-right tabular-nums">{format(shown)}</output>
    </div>
  )
}
