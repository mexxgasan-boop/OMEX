interface ProgressProps {
  label: string
  /** От 0 до 1. */
  value: number
}

/** Ход выполняющейся задачи. */
export function Progress({ label, value }: ProgressProps) {
  const percent = Math.floor(value * 100)
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={percent}
      className="h-1.5 overflow-hidden rounded-full bg-accent-soft"
    >
      <div
        className="h-full rounded-full bg-accent-hover transition-[width] duration-500"
        style={{ width: `${percent}%` }}
      />
    </div>
  )
}
