/** Знак MEXEDIT: буква M, середина которой — повёрнутый значок воспроизведения. Тот же рисунок в build-resources. */
export function Logo({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="var(--color-accent)" />
      <path d="M7 9h4.5v14H7zM20.5 9H25v14h-4.5zM12.5 9h7L16 17.5z" fill="var(--color-white)" />
    </svg>
  )
}
