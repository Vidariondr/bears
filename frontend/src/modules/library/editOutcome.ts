import type { EditEntry } from './api'

/** What became of a Recent edit, in a few words. */
export function editOutcome(entry: EditEntry): string {
  if (entry.undone) return 'Undone'
  if (entry.files.some((f) => f.outcome === 'pending_move')) {
    return entry.waiting_for_navidrome
      ? 'Moving after Navidrome scan (waiting for Navidrome)'
      : 'Moving after Navidrome scan'
  }
  const notMoved = entry.files.find((f) => f.outcome === 'not_moved')
  if (notMoved) {
    const note = notMoved.note ?? 'not moved'
    return note.charAt(0).toUpperCase() + note.slice(1)
  }
  return 'Done'
}

/** Whether a Recent edit gets an Undo button: not once undone, and never on an Undo itself
 * (an Undo is final; there's no Redo). */
export function canUndo(entry: EditEntry): boolean {
  return !entry.undone && entry.undo_of === null
}

export function hasPendingMove(entries: EditEntry[]): boolean {
  return entries.some((e) => e.files.some((f) => f.outcome === 'pending_move'))
}
