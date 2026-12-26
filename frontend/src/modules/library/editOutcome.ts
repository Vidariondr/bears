import type { EditEntry, EditFile } from './api'

const MOVING = 'moving after Navidrome scan'

/** What a Pending move or a move that didn't happen says (lower case), or null when every file
 * is done. */
function fileOutcome(files: EditFile[], waitingForNavidrome: boolean): string | null {
  if (files.some((f) => f.outcome === 'pending_move')) {
    return waitingForNavidrome ? `${MOVING} (waiting for Navidrome)` : MOVING
  }
  const notMoved = files.find((f) => f.outcome === 'not_moved')
  return notMoved ? (notMoved.note ?? 'not moved') : null
}

/** What became of a Recent edit, in a few words. An undone edit says when its Undo was, or
 * what its Undo's files are still doing. */
export function editOutcome(
  entry: EditEntry,
  formatTime: (iso: string) => string = (iso) => new Date(iso).toLocaleString(),
): string {
  if (entry.undone) {
    if (!entry.undo) return 'Undone'
    const undo = fileOutcome(entry.undo.files, entry.undo.waiting_for_navidrome)
    return undo ? `Undone · ${undo}` : `Undone ${formatTime(entry.undo.created_at)}`
  }
  const outcome = fileOutcome(entry.files, entry.waiting_for_navidrome)
  return outcome ? outcome.charAt(0).toUpperCase() + outcome.slice(1) : 'Done'
}

/** Whether a Recent edit gets an Undo button: not once undone, and never on an Undo itself
 * (an Undo is final; there's no Redo). */
export function canUndo(entry: EditEntry): boolean {
  return !entry.undone && entry.undo_of === null
}

/** Whether any Recent edit (or an Undo folded into one) still waits on a move. */
export function hasPendingMove(entries: EditEntry[]): boolean {
  return entries.some((e) =>
    [...e.files, ...(e.undo?.files ?? [])].some((f) => f.outcome === 'pending_move'),
  )
}
