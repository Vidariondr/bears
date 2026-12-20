import { describe, expect, it } from 'vitest'
import type { EditEntry, EditFile } from './api'
import { canUndo, editOutcome, hasPendingMove } from './editOutcome'

const FILE: EditFile = { track_id: 1, path: 'A/B/01 - X.mp3', move_to: null, outcome: 'done', note: null }

function entry(files: EditFile[], extra: Partial<EditEntry> = {}): EditEntry {
  return {
    id: 1,
    label: 'Edit “X”',
    created_at: '2026-12-19T10:00:00Z',
    undone: false,
    undo_of: null,
    waiting_for_navidrome: false,
    files,
    ...extra,
  }
}

describe('editOutcome', () => {
  it('says Done when every file is done', () => {
    expect(editOutcome(entry([FILE]))).toBe('Done')
  })

  it('says Undone once undone', () => {
    expect(editOutcome(entry([FILE], { undone: true }))).toBe('Undone')
  })

  it('names a Pending move, and Navidrome being unreachable', () => {
    const pending = { ...FILE, outcome: 'pending_move' as const, move_to: 'A/B/01 - Y.mp3' }
    expect(editOutcome(entry([pending]))).toBe('Moving after Navidrome scan')
    expect(editOutcome(entry([pending], { waiting_for_navidrome: true }))).toBe(
      'Moving after Navidrome scan (waiting for Navidrome)',
    )
  })

  it("gives the backend's note for a move that didn't happen", () => {
    const notMoved = { ...FILE, outcome: 'not_moved' as const, note: 'not moved: changed outside Bears' }
    expect(editOutcome(entry([notMoved]))).toBe('Not moved: changed outside Bears')
  })
})

describe('hasPendingMove', () => {
  it('is true while any entry waits on a move', () => {
    expect(hasPendingMove([entry([FILE]), entry([{ ...FILE, outcome: 'pending_move' }])])).toBe(true)
    expect(hasPendingMove([entry([FILE])])).toBe(false)
  })
})

describe('canUndo', () => {
  it('offers Undo on an edit not yet undone', () => {
    expect(canUndo(entry([FILE]))).toBe(true)
  })

  it('offers no Undo once undone, nor on an Undo entry', () => {
    expect(canUndo(entry([FILE], { undone: true }))).toBe(false)
    expect(canUndo(entry([FILE], { id: 2, label: 'Undo: Edit “X”', undo_of: 1 }))).toBe(false)
  })
})
