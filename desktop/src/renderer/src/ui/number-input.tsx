import { useState, type KeyboardEvent } from 'react'

interface NumberInputProps {
  labelledBy: string
  value: number
  unit?: string
  onCommit: (value: number) => Promise<void>
}

/** Целое число. Сохраняется по Enter или при уходе с поля; Escape возвращает прежнее. */
export function NumberInput({ labelledBy, value, unit, onCommit }: NumberInputProps) {
  const [draft, setDraft] = useState<string | null>(null)

  function commit() {
    if (draft === null) return
    const next = Number(draft)
    if (draft === '' || next === value) {
      setDraft(null)
      return
    }
    void onCommit(next).finally(() => setDraft((current) => (current === draft ? null : current)))
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    const step = { ArrowUp: 1, ArrowDown: -1 }[event.key]
    if (step) {
      event.preventDefault()
      setDraft(String(Math.max(0, Number(draft ?? value) + step)))
    } else if (event.key === 'Enter') {
      commit()
    } else if (event.key === 'Escape') {
      setDraft(null)
    }
  }

  return (
    <label className="flex h-8 w-28 items-center gap-2 rounded-lg border border-line-strong bg-raised px-3 focus-within:border-accent-hover hover:border-faint">
      <input
        type="text"
        inputMode="numeric"
        aria-labelledby={labelledBy}
        value={draft ?? value}
        onChange={(event) => setDraft(event.target.value.replace(/\D/g, '').slice(0, 6))}
        onBlur={commit}
        onKeyDown={onKeyDown}
        className="w-full min-w-0 bg-transparent text-right tabular-nums outline-none"
      />
      {unit && <span className="shrink-0 text-faint">{unit}</span>}
    </label>
  )
}
