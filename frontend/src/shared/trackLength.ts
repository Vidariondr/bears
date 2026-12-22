function pad(n: number): string {
  return String(n).padStart(2, '0')
}

/** "3:07", or "1:02:05" past an hour; blank when the length isn't known. */
export function trackLength(seconds: number | null | undefined): string {
  if (seconds == null) return ''
  const total = Math.round(seconds)
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  return h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`
}
