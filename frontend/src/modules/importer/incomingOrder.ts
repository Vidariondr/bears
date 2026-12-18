import type { PendingImport } from './api'

// Statuses after which an Incoming track has left the import queue (it's no longer "incoming").
const TERMINAL_STATUSES = new Set(['accepted', 'rejected', 'missing'])

export type IncomingState = 'error' | 'awaiting_review' | 'matching'

export function incomingState(track: PendingImport): IncomingState {
  if (track.status === 'error') return 'error'
  if (track.status === 'needs_review') return 'awaiting_review'
  return 'matching'
}

const STATE_RANK: Record<IncomingState, number> = { error: 0, awaiting_review: 1, matching: 2 }

/**
 * Every non-terminal Incoming track, ordered errors → awaiting review → still matching, each
 * group oldest first (so a downloader batch is reviewed in the order it arrived).
 */
export function orderIncoming(tracks: PendingImport[]): PendingImport[] {
  return tracks
    .filter((t) => !TERMINAL_STATUSES.has(t.status))
    .sort(
      (a, b) =>
        STATE_RANK[incomingState(a)] - STATE_RANK[incomingState(b)] ||
        a.created_at.localeCompare(b.created_at),
    )
}

/**
 * The Incoming track to open after `handledId` was accepted/rejected: the next one awaiting
 * review after it in `ordered`, wrapping to the first one awaiting review; null if none are left.
 */
export function nextAwaitingReview(ordered: PendingImport[], handledId: string | null): string | null {
  const awaiting = ordered.filter((t) => incomingState(t) === 'awaiting_review')
  const pos = ordered.findIndex((t) => t.id === handledId)
  const after = awaiting.find((t) => t.id !== handledId && ordered.indexOf(t) > pos)
  return (after ?? awaiting.find((t) => t.id !== handledId))?.id ?? null
}

// Candidate sources that only read back the file's own tags/filename, not a real lookup.
const FALLBACK_SOURCES = new Set(['tags-only', 'filename'])

/** "No match found": no Candidate came from a real source (only tags-only/filename fallbacks). */
export function isNoMatchFound(track: PendingImport): boolean {
  return !track.candidates.some((c) => !FALLBACK_SOURCES.has(c.source))
}

export function displayName(track: PendingImport): string {
  return track.source_path.split(/[\\/]/).pop() ?? track.source_path
}

/**
 * The file name as a title, for a list row without a title tag: extension, underscores and
 * bracketed junk ("(Official Video)", "[HD]") dropped. The full name if nothing is left.
 */
export function filenameTitle(track: PendingImport): string {
  const name = displayName(track)
  const cleaned = name
    .replace(/\.[^.]+$/, '')
    .replaceAll('_', ' ')
    .replace(/\([^()]*\)|\[[^[\]]*\]/g, ' ')
    .split(/\s+/)
    .filter(Boolean)
    .join(' ')
  return cleaned || name
}
