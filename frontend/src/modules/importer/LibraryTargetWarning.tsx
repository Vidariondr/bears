import type { LibraryTarget } from './api'

type Props = {
  /** Where Accept would put the track (`useLibraryTarget`, following the manual-edit form). */
  target: LibraryTarget | null
}

/**
 * Inline "already in your library" warning shown before Accept, with what replacing the existing
 * file does in Navidrome in plain words (the backend's `replace_verdict`; the technical PID reason
 * is a tooltip).
 * Accept itself still asks for "Replace anyway"; this makes the collision visible while choosing.
 * Warning-styled, never danger: no verdict is a certain loss (a Replace keeps the track's
 * favorites, ratings and playlist entries).
 */
export function LibraryTargetWarning({ target }: Props) {
  if (!target?.exists) return null

  return (
    <div
      role="status"
      className="space-y-1 rounded border border-warning/60 bg-warning/10 p-2 text-sm text-fg"
    >
      <p>
        This track is already in your library at{' '}
        <code className="break-all text-xs">{target.target_path}</code>
      </p>
      <p className="text-xs" title={target.pid_reason ?? undefined}>
        {target.replace_verdict}
      </p>
    </div>
  )
}
