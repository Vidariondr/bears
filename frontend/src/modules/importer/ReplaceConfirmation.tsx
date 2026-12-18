import { BUTTON_SECONDARY } from './tagFields'

/**
 * In-page confirmation shown when Accept was refused because a file already exists at the target
 * library path (HTTP 409), whatever the Navidrome PID verdict. `message` is the API's detail, plain
 * copy: the target path and what replacing does to favorites, ratings and playlists (the technical
 * `pid_reason` is only LibraryTargetWarning's tooltip). "Replace anyway" retries with `force`.
 * Warning-styled like that warning: no verdict is a certain loss (issue 25); only the button that
 * overwrites the library file is danger-styled.
 */
export function ReplaceConfirmation({
  message,
  busy,
  onReplace,
  onCancel,
}: {
  message: string
  busy: boolean
  onReplace: () => void
  onCancel: () => void
}) {
  return (
    <div role="alert" className="space-y-2 rounded border border-warning/60 bg-warning/10 p-2 text-sm">
      <p className="break-words text-fg">
        {message || 'This track is already in your library. Replace it?'}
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
