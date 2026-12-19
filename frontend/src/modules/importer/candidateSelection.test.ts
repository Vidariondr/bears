import { describe, expect, it } from 'vitest'
import type { TrackCandidate } from './api'
import { selectedCandidate } from './candidateSelection'

function candidate(id: string, title: string): TrackCandidate {
  return { id, title, source: 'itunes', confidence: 0.5, fits_existing_album: false }
}

describe('the selected Candidate', () => {
  it('is the first one until the user picks another', () => {
    const candidates = [candidate('a', 'First'), candidate('b', 'Second')]

    expect(selectedCandidate(candidates, undefined)?.title).toBe('First')
  })

  it('stays the one picked when the list changes order', () => {
    const before = [candidate('a', 'First'), candidate('b', 'Second')]
    const after = [candidate('new', 'Newcomer'), ...before.reverse()]

    expect(selectedCandidate(after, 'b')?.title).toBe('Second')
  })

  it('falls back to the first one when the picked one is gone', () => {
    expect(selectedCandidate([candidate('a', 'First')], 'gone')?.title).toBe('First')
  })

  it('is none without Candidates', () => {
    expect(selectedCandidate([], 'a')).toBeUndefined()
  })
})
