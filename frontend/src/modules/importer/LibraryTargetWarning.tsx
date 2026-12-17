import type { LibraryTarget } from './api'

type Props = {
  /** Where Accept would put the track (`useLibraryTarget`, following the manual-edit form). */
  target: LibraryTarget | null
}

/**
 * Inline "already in your library" warning shown before Accept, with the Navidrome PID verdict
 * for replacing the existing file in plain words (the technical reason is a tooltip). Accept itself
 * still asks for "Replace anyway"; this makes the collision visible while choosing.
 */
export function LibraryTargetWarning({ target }: Props) {
  if (!target?.exists) return null

  // pid_changes is null when the existing file's tags can't be read: the verdict is unknown.
  const pidSafe = target.pid_changes === false
  const verdict =
    target.pid_changes === true
      ? 'Replacing it makes Navidrome treat it as a new track, so its favorites, ratings and playlist entries will be lost.'
      : target.pid_changes === false
        ? 'Replacing it is safe: favorites, ratings and playlists carry over.'
        : "Bears couldn't read the existing file, so it can't tell whether favorites, ratings and playlists will carry over."
  return (
    <div
      role="status"
      className={`space-y-1 rounded border p-2 text-sm ${
        pidSafe
          ? 'border-warning/60 bg-warning/10 text-fg'
          : 'border-danger/60 bg-danger/10 text-danger'
      }`}
    >
      <p>
        This track is already in your library at{' '}
        <code className="break-all text-xs">{target.target_path}</code>
      </p>
      <p className="text-xs" title={target.pid_reason ?? undefined}>
        {verdict}
      </p>
    </div>
  )
}
