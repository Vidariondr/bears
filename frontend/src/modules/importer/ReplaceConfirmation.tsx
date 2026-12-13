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
    <div role="alert" className="space-y-2 rounded border border-red-700 p-2 text-sm dark:border-red-400">
      <p className="break-words text-red-700 dark:text-red-400">
        {reason || 'This track already exists in your library.'}
      </p>
      <p className="text-xs text-bear-brown-500 dark:text-bear-brown-300">
        Accepting replaces the library file. If its Navidrome PID changes, favorites and playlists
        pointing at it can be orphaned.
      </p>
      <div className="flex gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={onReplace}
          className="rounded bg-red-700 px-2 py-1 text-xs font-semibold text-white hover:bg-red-600 disabled:opacity-50"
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
