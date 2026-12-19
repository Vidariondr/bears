import { describe, expect, it } from 'vitest'
import type { LibraryFit } from './api'
import { libraryFitText } from './libraryFit'

const fills: LibraryFit = { kind: 'fills', probable: false, album: 'Discovery', disc: 1, track: 1, discs: 1 }

describe('what a Library Candidate says', () => {
  it('names the Missing track it fills', () => {
    expect(libraryFitText(fills)).toBe('Fills track 1 of Discovery')
  })

  it('names the disc only for a Release with several', () => {
    expect(libraryFitText({ ...fills, disc: 2, track: 4, discs: 2 })).toBe('Fills disc 2 track 4 of Discovery')
  })

  it('says where a duplicate already is', () => {
    expect(libraryFitText({ ...fills, kind: 'duplicate' })).toBe('Already in your Library as Discovery track 1')
  })

  it('is weaker when only the title matched', () => {
    expect(libraryFitText({ ...fills, probable: true })).toBe('Probably fills track 1 of Discovery')
    expect(libraryFitText({ ...fills, kind: 'duplicate', probable: true })).toBe(
      'Probably already in your Library as Discovery track 1',
    )
  })
})
