import { BUTTON_SECONDARY } from './tagFields'

/**
 * In-page confirmation shown when Accept was refused because it would replace a track
 * Navidrome already knows about (HTTP 409). "Replace anyway" retries with `force`.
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
      <p className="text-red-700 dark:text-red-400">
        This track already exists in your library, and accepting could change a track Navidrome already
        knows about — which can orphan favorites or playlists.
      </p>
      {reason && <p className="text-xs text-bear-brown-500 dark:text-bear-brown-300">{reason}</p>}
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
