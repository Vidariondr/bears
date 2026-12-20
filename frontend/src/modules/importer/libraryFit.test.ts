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

  it('says when the file was downloaded for that Missing track', () => {
    expect(libraryFitText({ ...fills, track: 3, requested: true })).toBe('Fills track 3 of Discovery (requested)')
  })

  it('names both album names when it joins an album by name', () => {
    const joins: LibraryFit = { kind: 'joins', probable: false, album: 'Doolittle', track_album: 'Doolittle (Remastered)' }
    expect(libraryFitText(joins)).toBe(
      'This track says “Doolittle (Remastered)”; Accept files it under your “Doolittle”.',
    )
  })

  it('says the release differs when the album names are equal', () => {
    const joins: LibraryFit = { kind: 'joins', probable: false, album: 'The Slip', track_album: 'The Slip' }
    expect(libraryFitText(joins)).toBe('This track is from another release of “The Slip”; Accept files it under yours.')
  })

  it('is weaker when only the title matched', () => {
    expect(libraryFitText({ ...fills, probable: true })).toBe('Probably fills track 1 of Discovery')
    expect(libraryFitText({ ...fills, kind: 'duplicate', probable: true })).toBe(
      'Probably already in your Library as Discovery track 1',
    )
  })
})
