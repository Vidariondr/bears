import { describe, expect, it } from 'vitest'
import type { LibraryFit, TrackCandidate } from './api'
import { joiningBadge, libraryFitText } from './libraryFit'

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

const candidate: TrackCandidate = { id: 'c', source: 'musicbrainz', confidence: 0.9, album: 'Waveforms', fits_existing_album: false }
const fromLibrary = (fit: LibraryFit): TrackCandidate => ({ ...candidate, source: 'library', album: fit.album, library_fit: fit })

describe('the badge on a Candidate that joins an album in your Library', () => {
  it('names the Missing track a Library Candidate fills', () => {
    expect(joiningBadge(fromLibrary({ ...fills, track: 3, requested: true }))).toEqual({
      album: 'Discovery',
      detail: 'fills track 3 (requested)',
      tooltip: 'Accepting it adds the missing track to this album in your Library',
    })
    expect(joiningBadge(fromLibrary({ ...fills, disc: 2, track: 4, discs: 2, probable: true }))?.detail).toBe(
      'probably fills disc 2 track 4',
    )
  })

  it('names the album name the track came with when it joins by name', () => {
    const joins: LibraryFit = { kind: 'joins', probable: false, album: 'Doolittle', track_album: 'Doolittle (Remastered)' }
    expect(joiningBadge(fromLibrary(joins))).toEqual({
      album: 'Doolittle',
      detail: 'the track says “Doolittle (Remastered)”',
      tooltip: 'This track says “Doolittle (Remastered)”; Accept files it under your “Doolittle”.',
    })
  })

  it('says another release when the names are the same', () => {
    const joins: LibraryFit = { kind: 'joins', probable: false, album: 'AVĪCI (01)', track_album: 'AVĪCI (01)' }
    expect(joiningBadge(fromLibrary(joins))?.detail).toBe('from another release')
  })

  it('counts the tracks an Existing album already has', () => {
    expect(joiningBadge({ ...candidate, fits_existing_album: true, existing_album_track_count: 1 })).toEqual({
      album: 'Waveforms',
      detail: '1 track already',
      tooltip: "Accepting it adds the track to this album's folder in your Library",
    })
    expect(
      joiningBadge({ ...candidate, fits_existing_album: true, existing_album_track_count: 5 })?.detail,
    ).toBe('5 tracks already')
  })

  it('is absent on a Candidate that joins nothing, a duplicate or a Replacement', () => {
    expect(joiningBadge(candidate)).toBeNull()
    expect(joiningBadge(fromLibrary({ ...fills, kind: 'duplicate' }))).toBeNull()
    const replacement = { track_id: 1, album: 'X', disc: null, track: 1, old: { format: 'mp3', bitrate: null, length: null }, new: { format: 'flac', bitrate: null, length: null }, length_differs: false, waiting: null }
    expect(joiningBadge({ ...candidate, fits_existing_album: true, replacement })).toBeNull()
  })
})
