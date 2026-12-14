import { BUTTON_SECONDARY } from './tagFields'

/**
 * In-page confirmation shown when Accept was refused because a file already exists at the target
 * library path (HTTP 409), whatever the Navidrome PID verdict. `reason` is the API's detail: the
 * target path and the verdict (changes / doesn't change / unknown). "Replace anyway" retries
 * with `force`.
 */
export function ReplaceConfirmation({
  reason,
  busy,
  onReplace,
  onCancel,
}: {
  reason: string
  busy: boolean
  onReplace: () => void
  onCancel: () => void
}) {
  return (
    <div role="alert" className="space-y-2 rounded border border-danger/60 bg-danger/10 p-2 text-sm">
      <p className="break-words text-danger">
        {reason || 'This track is already in your library. Replace it?'}
      </p>
      <div className="flex gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={onReplace}
          className="rounded bg-danger px-2 py-1 text-xs font-semibold text-surface hover:bg-danger/85 disabled:opacity-50"
        >
          Replace anyway
        </button>
        <button type="button" disabled={busy} onClick={onCancel} className={BUTTON_SECONDARY}>
          Cancel
        </button>
      </div>
    </div>
  )
}
