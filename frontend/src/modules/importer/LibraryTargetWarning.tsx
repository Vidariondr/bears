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
 * for replacing the existing file. Accept itself still refuses PID-changing replacements until
 * the user confirms "Replace anyway"; this makes the collision visible while choosing.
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

  const pidChanges = target.pid_changes === true
  return (
    <div
      role="status"
      className={`space-y-1 rounded border p-2 text-sm ${
        pidChanges
          ? 'border-red-700 text-red-700 dark:border-red-400 dark:text-red-400'
          : 'border-bear-yellow-500 text-bear-brown-700 dark:border-bear-yellow-300 dark:text-bear-brown-100'
      }`}
    >
      <p>
        This track already exists in your library at{' '}
        <code className="break-all text-xs">{target.target_path}</code>
      </p>
      <p className="text-xs">
        {pidChanges
          ? 'Replacing it would change its Navidrome PID, which can orphan favorites and playlists: '
          : 'Replacing it keeps its Navidrome PID, so favorites and playlists are kept: '}
        {target.pid_reason}
      </p>
    </div>
  )
}
