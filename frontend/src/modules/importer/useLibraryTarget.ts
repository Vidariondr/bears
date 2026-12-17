import { useEffect, useState } from 'react'
import { checkLibraryTarget, type LibraryTarget, type TagsOverride } from './api'

/**
 * Where Accept would put the Incoming track, for the selected Candidate plus any manual-edit tags:
 * the target path, whether a library track is already there, and that album folder's Folder
 * cover. `target` is null before the first answer, when `candidateIndex` is null (nothing to
 * accept yet) or when the check fails (Accept reports any real problem). Debounced so typing in
 * the manual-edit form doesn't fire a request per keystroke.
 */
export function useLibraryTarget(
  trackId: string,
  candidateIndex: number | null,
  tagsOverride: TagsOverride | null,
): { target: LibraryTarget | null; current: boolean } {
  const [target, setTarget] = useState<{ key: string; value: LibraryTarget } | null>(null)
  const key = JSON.stringify([trackId, candidateIndex, tagsOverride])

  useEffect(() => {
    if (candidateIndex === null) return
    let cancelled = false
    const timer = setTimeout(() => {
      const override = JSON.parse(key)[2] as TagsOverride | null
      checkLibraryTarget(trackId, candidateIndex, override ?? undefined)
        .then((value) => {
          if (!cancelled) setTarget({ key, value })
        })
        .catch(() => {
          if (!cancelled) setTarget(null)
        })
    }, 250)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [trackId, candidateIndex, key])

  // The last answer stays up while the next loads (so a warning doesn't flicker between two
  // Candidates); `current` says whether it's for what's selected now.
  return { target: target?.value ?? null, current: target?.key === key }
}
