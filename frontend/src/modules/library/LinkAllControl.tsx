import { useCallback, useEffect, useRef, useState } from 'react'
import { BUTTON_SECONDARY } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { cancelLinkAll, getLinkAll, startLinkAll, type LinkAllState } from './api'
import { linkAllProgress } from './linkAll'

const POLL_RUNNING_MS = 2000
const POLL_IDLE_MS = 30000

type Props = {
  /** Link all saved more proposals (or finished): the album table's counts are out of date. */
  onProposed: () => void
}

/** "Link all albums" next to Rescan: starts the job that proposes a Release for every unlinked
 * album it is confident about, shows its progress (albums done / total) and cancels it. */
export function LinkAllControl({ onProposed }: Props) {
  const [state, setState] = useState<LinkAllState | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const lastProposed = useRef<string | null>(null)

  const poll = useCallback(async () => {
    try {
      const loaded = await getLinkAll()
      setState(loaded)
      const seen = `${loaded.proposed}|${loaded.skipped}|${loaded.running}`
      if (lastProposed.current !== null && lastProposed.current !== seen) onProposed()
      lastProposed.current = seen
    } catch {
      // The next poll tries again.
    }
  }, [onProposed])

  const running = state?.running ?? false
  useEffect(() => {
    void poll()
    const interval = setInterval(poll, running ? POLL_RUNNING_MS : POLL_IDLE_MS)
    return () => clearInterval(interval)
  }, [poll, running])

  async function act(action: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await action()
      await poll()
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-1 text-right">
      <div className="flex flex-wrap items-center justify-end gap-2">
        {running ? (
          <>
            <p role="status" className="text-xs text-muted">
              {linkAllProgress(state?.progress ?? null)}
            </p>
            <button type="button" disabled={busy} onClick={() => act(cancelLinkAll)} className={BUTTON_SECONDARY}>
              Cancel
            </button>
          </>
        ) : (
          <>
            <button
              type="button"
              disabled={busy}
              onClick={() => act(() => startLinkAll(false))}
              title="Propose a Release for every unlinked album; nothing is linked until you confirm"
              className={BUTTON_SECONDARY}
            >
              Link all albums
            </button>
            {state && state.skipped > 0 && (
              <button
                type="button"
                disabled={busy}
                onClick={() => act(() => startLinkAll(true))}
                title="Try again the albums an earlier run found no sure Release for"
                className="text-xs text-muted underline-offset-2 hover:text-fg hover:underline disabled:opacity-50"
              >
                Retry skipped · {state.skipped.toLocaleString('en-US')}
              </button>
            )}
          </>
        )}
      </div>
      {error && <p className="text-xs text-danger">{error}</p>}
    </div>
  )
}
