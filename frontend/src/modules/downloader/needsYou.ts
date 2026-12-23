import { useEffect, useState } from 'react'
import { getNeedsYouCount } from './api'

const POLL_INTERVAL_MS = 15000
const CHANGED = 'bears:downloader-needs-you'

/** Tell the nav badge the Needs you count the Downloader page just loaded. */
export function announceNeedsYou(count: number) {
  window.dispatchEvent(new CustomEvent<number>(CHANGED, { detail: count }))
}

/** How many Download requests wait for the user (the Downloader's nav badge): polled while
 * `enabled`, and updated at once when the Downloader page loads its sections. 0 when unknown. */
export function useNeedsYouCount(enabled: boolean): number {
  const [count, setCount] = useState(0)
  useEffect(() => {
    if (!enabled) return
    let live = true
    const load = () =>
      getNeedsYouCount()
        .then((data) => {
          if (live) setCount(data.count)
        })
        .catch(() => {}) // the badge just keeps its last count
    const onChange = (event: Event) => setCount((event as CustomEvent<number>).detail)
    void load()
    const interval = setInterval(load, POLL_INTERVAL_MS)
    window.addEventListener(CHANGED, onChange)
    return () => {
      live = false
      clearInterval(interval)
      window.removeEventListener(CHANGED, onChange)
    }
  }, [enabled])
  return count
}
