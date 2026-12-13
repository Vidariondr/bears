import { useEffect, useState } from 'react'
import { checkLibraryTarget, type LibraryTarget, type TagsOverride } from './api'

type Props = {
  trackId: string
  candidateIndex: number | null
  /** Manual-edit tags while the form is open; they change where the track would land. */
  tagsOverride?: TagsOverride
}

/**
 * Inline "already in your library" warning shown before Accept, with the Navidrome PID verdict
 * for replacing the existing file in plain words (the technical reason is a tooltip). Accept itself
 * still asks for "Replace anyway"; this makes the collision visible while choosing.
 */
export function LibraryTargetWarning({ trackId, candidateIndex, tagsOverride }: Props) {
  const [target, setTarget] = useState<LibraryTarget | null>(null)
  const overrideKey = JSON.stringify(tagsOverride ?? null)

  useEffect(() => {
    let cancelled = false
    // Debounced so typing in the manual-edit form doesn't fire a request per keystroke.
    const timer = setTimeout(() => {
      const override = JSON.parse(overrideKey) as TagsOverride | null
      checkLibraryTarget(trackId, candidateIndex, override ?? undefined)
        .then((result) => {
          if (!cancelled) setTarget(result)
        })
        .catch(() => {
          // Best-effort: Accept reports any real problem (bad template, out-of-range index).
          if (!cancelled) setTarget(null)
        })
    }, 250)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [trackId, candidateIndex, overrideKey])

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
          ? 'border-bear-yellow-500 text-bear-brown-700 dark:border-bear-yellow-300 dark:text-bear-brown-100'
          : 'border-red-700 text-red-700 dark:border-red-400 dark:text-red-400'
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
