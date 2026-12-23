/** Track time as "m:ss.cc" (hundredths cut, not rounded, so it never shows "0:60.00"). */
export function formatTime(seconds: number): string {
  const hundredths = Math.floor(Math.max(0, seconds) * 100 + 1e-6)
  const m = Math.floor(hundredths / 6000)
  const rest = hundredths - m * 6000
  const s = Math.floor(rest / 100)
  const c = rest % 100
  return `${m}:${String(s).padStart(2, '0')}.${String(c).padStart(2, '0')}`
}

/** The track time at `x` CSS pixels across a waveform `width` wide that shows [from, to],
 * kept within what it shows. */
export function timeAt(x: number, width: number, from: number, to: number): number {
  if (width <= 0) return from
  const f = Math.min(1, Math.max(0, x / width))
  return from + f * (to - from)
}
