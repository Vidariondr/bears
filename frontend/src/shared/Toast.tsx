import { createContext, useContext, useState, useSyncExternalStore, type ReactNode } from 'react'
import { createToasts, type Toasts } from './toasts'

const ToastContext = createContext<Toasts | null>(null)

/**
 * The app's one toast (`toasts.ts`), mounted once in the app shell: `useToast().show(text)`
 * from any page under it. It sits at the bottom of the window, above the bottom navigation, the
 * floating player and a page's sticky bar, and is announced politely (`role="status"`).
 */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts] = useState(createToasts)
  return (
    <ToastContext.Provider value={toasts}>
      {children}
      <Toaster toasts={toasts} />
    </ToastContext.Provider>
  )
}

export function useToast(): Pick<Toasts, 'show'> {
  const toasts = useContext(ToastContext)
  if (!toasts) throw new Error('useToast needs a ToastProvider')
  return toasts
}

function Toaster({ toasts }: { toasts: Toasts }) {
  const toast = useSyncExternalStore(toasts.subscribe, toasts.current)
  // The live region stays mounted, so a screen reader hears each toast as it appears. Its
  // offsets clear the phone's bottom tab bar plus the floating player (and the Download bar);
  // from md (768px) there's no tab bar, and it starts right of the side rail.
  return (
    <div
      role="status"
      aria-live="polite"
      className="pointer-events-none fixed inset-x-4 bottom-[calc(12rem+env(safe-area-inset-bottom))] z-40 flex justify-center md:right-4 md:bottom-32 md:left-[calc(5.25rem+1rem)]"
    >
      {toast && (
        <div
          key={toast.id}
          className="pointer-events-auto flex max-w-md items-start gap-3 rounded border border-line bg-fg px-3 py-2 text-sm text-surface shadow-lg"
        >
          <span className="min-w-0 break-words">{toast.text}</span>
          <button
            type="button"
            aria-label="Dismiss"
            title="Dismiss"
            className="-mr-1 shrink-0 rounded px-1.5 text-surface/70 hover:bg-surface/15 hover:text-surface"
            onClick={toasts.dismiss}
          >
            ×
          </button>
        </div>
      )}
    </div>
  )
}
