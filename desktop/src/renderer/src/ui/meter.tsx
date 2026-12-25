interface MeterProps {
  label: string
  /** Проценты; null — показаний нет. */
  value: number | null
  text: string
}

/** Уровень загрузки: заполнение акцентом по дорожке того же тона. */
export function Meter({ label, value, text }: MeterProps) {
  return (
    <div className="flex items-center gap-2.5">
      <span className="w-9 text-muted">{label}</span>
      <div
        role="meter"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={value ?? 0}
        aria-valuetext={text}
        className="h-1 flex-1 overflow-hidden rounded-full bg-accent-soft"
      >
        <div
          className="h-full rounded-full bg-accent-hover transition-[width] duration-500"
          style={{ width: `${value ?? 0}%` }}
        />
      </div>
      <span className="w-9 text-right tabular-nums">{text}</span>
    </div>
  )
}
