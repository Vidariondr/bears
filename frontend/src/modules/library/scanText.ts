/** The words the Library screen puts on the Library scan and on track rows. */

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

function pad(n: number): string {
  return String(n).padStart(2, '0')
}

function count(n: number): string {
  return n.toLocaleString('en-US')
}

/** "Last scanned 14:02" for a scan today, "Last scanned 3 Dec, 09:05" for an older one. */
export function lastScanned(finishedAt: Date, now: Date): string {
  const time = `${pad(finishedAt.getHours())}:${pad(finishedAt.getMinutes())}`
  const today = finishedAt.toDateString() === now.toDateString()
  return today
    ? `Last scanned ${time}`
    : `Last scanned ${finishedAt.getDate()} ${MONTHS[finishedAt.getMonth()]}, ${time}`
}

export function scanChanges(scan: { added: number; removed: number; changed: number }): string {
  return `${count(scan.added)} added, ${count(scan.removed)} removed, ${count(scan.changed)} changed`
}

/** The first-scan banner. */
export function readingProgress(progress: { done: number; total: number | null }): string {
  if (progress.total == null) return 'Reading your library…'
  return `Reading your library: ${count(progress.done)} / ${count(progress.total)} files`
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
