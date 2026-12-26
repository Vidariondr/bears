import { useCallback, useEffect, useRef } from 'react'

/** Save a form a moment after the user stops typing. `flush` saves what's waiting now (before
 * Accept album), `cancel` forgets it (another Release was chosen). */
export function useDebouncedSave<T>(save: (value: T) => Promise<void>, delayMs = 400) {
  const pending = useRef<{ value: T } | null>(null)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const saving = useRef<Promise<void>>(Promise.resolve())
  const saveRef = useRef(save)
  saveRef.current = save

  const flush = useCallback(async () => {
    if (timer.current) clearTimeout(timer.current)
    timer.current = null
    const waiting = pending.current
    pending.current = null
    if (waiting) saving.current = saving.current.then(() => saveRef.current(waiting.value))
    await saving.current
  }, [])

  const schedule = useCallback(
    (value: T) => {
      pending.current = { value }
      if (timer.current) clearTimeout(timer.current)
      timer.current = setTimeout(() => void flush().catch(() => {}), delayMs)
    },
    [delayMs, flush],
  )

  const cancel = useCallback(() => {
    if (timer.current) clearTimeout(timer.current)
    timer.current = null
    pending.current = null
  }, [])

  useEffect(() => cancel, [cancel])
  return { schedule, flush, cancel }
}
