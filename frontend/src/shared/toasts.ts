/**
 * The app's toast: one short message at a time, gone after `TOAST_MS` or when dismissed. A new
 * one replaces the one showing (and gets its own full time). `Toaster` shows it; `useToast` is
 * how a page shows one.
 */

export const TOAST_MS = 4000

export type Toast = {
  /** New for every toast, so a repeated text is announced again. */
  id: number
  text: string
}

export function createToasts() {
  let toast: Toast | null = null
  let nextId = 1
  let timer: ReturnType<typeof setTimeout> | undefined
  const listeners = new Set<() => void>()

  function set(next: Toast | null) {
    clearTimeout(timer)
    toast = next
    if (next) timer = setTimeout(() => set(null), TOAST_MS)
    for (const listener of listeners) listener()
  }

  return {
    current: () => toast,
    show: (text: string) => set({ id: nextId++, text }),
    dismiss: () => set(null),
    subscribe: (listener: () => void) => {
      listeners.add(listener)
      return () => {
        listeners.delete(listener)
      }
    },
  }
}

export type Toasts = ReturnType<typeof createToasts>
