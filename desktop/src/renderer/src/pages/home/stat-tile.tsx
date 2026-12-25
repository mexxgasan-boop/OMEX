/** Одно число с подписью. null — данные ещё загружаются. */
export function StatTile({ label, value }: { label: string; value: string | null }) {
  return (
    <div className="rounded-xl border border-line bg-panel px-5 py-4">
      <p className="text-muted">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value ?? <span className="text-faint">—</span>}</p>
    </div>
  )
}
