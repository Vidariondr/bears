/** Track time as "m:ss.cc" (hundredths cut, not rounded, so it never shows "0:60.00"). */
export function formatTime(seconds: number): string {
  const hundredths = Math.floor(Math.max(0, seconds) * 100 + 1e-6)
  const m = Math.floor(hundredths / 6000)
  const rest = hundredths - m * 6000
  const s = Math.floor(rest / 100)
  const c = rest % 100
  return `${m}:${String(s).padStart(2, '0')}.${String(c).padStart(2, '0')}`
}

/** A typed time ("m:ss.cc", "m:ss" or plain seconds) in seconds, or null if it isn't one. */
export function parseTime(text: string): number | null {
  const m = /^\s*(?:(\d+):)?(\d+(?:\.\d*)?)\s*$/.exec(text)
  if (!m) return null
  const seconds = Number(m[2])
  if (m[1] !== undefined && seconds >= 60) return null
  return (m[1] !== undefined ? Number(m[1]) * 60 : 0) + seconds
}

/** A fade's length as "3.0 s". */
export function formatFade(seconds: number): string {
  return `${Math.max(0, seconds).toFixed(1)} s`
}

/** A typed fade length in seconds ("2.5", "3.0 s", or a time like "0:02"), or null. */
export function parseFade(text: string): number | null {
  return parseTime(text.replace(/\s*s\s*$/, ''))
}

/** The track time at `x` CSS pixels across a waveform `width` wide that shows [from, to],
 * kept within what it shows. */
export function timeAt(x: number, width: number, from: number, to: number): number {
  if (width <= 0) return from
  const f = Math.min(1, Math.max(0, x / width))
  return from + f * (to - from)
}
