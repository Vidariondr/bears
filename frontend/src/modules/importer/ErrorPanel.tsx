import { useEffect, useState } from 'react'
import { rejectPending, retryPending, type PendingImport } from './api'
import { BandPortal, type BandSlots } from './DetailBand'
import { errorDetail } from './ReviewPanel'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from './tagFields'

type Props = {
  track: PendingImport
  /** The detail panel's header band, where Retry and Reject go. */
  slots: BandSlots
  /** Retry put the Incoming track back to still-matching; the page swaps in the updated row. */
  onTrackUpdated: (track: PendingImport) => void
  /** The Incoming track was rejected; the page advances to the next one. */
  onHandled: () => void
}

/**
 * Detail panel body for an Incoming track whose matching errored. No manual tagging here: the
 * file most likely can't be read or written, so the only ways forward are Retry and Reject.
 */
export function ErrorPanel({ track, slots, onTrackUpdated, onHandled }: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // A failed Retry/Reject shows its error under the band; bring it into view if scrolled down.
  const { revealNotices } = slots
  useEffect(() => {
    if (error) revealNotices()
  }, [error, revealNotices])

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
    <>
      <BandPortal slot={slots.actions}>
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
      </BandPortal>

      <BandPortal slot={slots.notices}>{error && <p className="text-sm text-danger">{error}</p>}</BandPortal>

      <div className="rounded border border-danger/60 bg-danger/10 p-3 text-sm text-danger">
        <p className="font-semibold">Matching failed</p>
        <p className="mt-1 break-words font-mono text-xs">{track.error ?? 'unknown error'}</p>
      </div>
    </>
  )
}
