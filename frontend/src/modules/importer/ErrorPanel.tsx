import { useState } from 'react'
import { rejectPending, retryPending, type PendingImport } from './api'
import { errorDetail } from './ReviewPanel'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from './tagFields'

type Props = {
  track: PendingImport
  /** Retry put the Incoming track back to still-matching; the page swaps in the updated row. */
  onTrackUpdated: (track: PendingImport) => void
  /** The Incoming track was rejected; the page advances to the next one. */
  onHandled: () => void
}

/**
 * Detail panel body for an Incoming track whose matching errored. No manual tagging here: the
 * file most likely can't be read or written, so the only ways forward are Retry and Reject.
 */
export function ErrorPanel({ track, onTrackUpdated, onHandled }: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-3">
      <div className="rounded border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-800 dark:bg-red-950/40 dark:text-red-300">
        <p className="font-semibold">Matching failed</p>
        <p className="mt-1 break-words font-mono text-xs">{track.error ?? 'unknown error'}</p>
      </div>

      {error && <p className="text-sm text-red-700 dark:text-red-400">{error}</p>}

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => run(async () => onTrackUpdated(await retryPending(track.id)))}
          title="Run matching again, e.g. after a network or API outage"
          className={BUTTON_PRIMARY}
        >
          Retry
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() =>
            run(async () => {
              await rejectPending(track.id)
              onHandled()
            })
          }
          title="Not the right song, or a bad rip"
          className={BUTTON_SECONDARY}
        >
          Reject
        </button>
      </div>
    </div>
  )
}
