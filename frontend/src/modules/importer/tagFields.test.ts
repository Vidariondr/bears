import { describe, expect, it } from 'vitest'
import type { TrackCandidate } from './api'
import { buildOverride, formFromCandidate, proposedCell } from './tagFields'

const FEATURED: TrackCandidate = {
  id: 'c1',
  source: 'musicbrainz',
  confidence: 0.9,
  fits_existing_album: false,
  title: 'We Found Love',
  artist: 'Rihanna feat. Calvin Harris',
  artists: ['Rihanna', 'Calvin Harris'],
  album: 'Talk That Talk',
  album_artist: 'Rihanna',
  album_artists: ['Rihanna'],
  track: 12,
}

describe('Edit tags', () => {
  it('is pre-filled with the Separate artists, names separated by "; "', () => {
    const form = formFromCandidate(FEATURED)
    expect([form.artists, form.album_artists]).toEqual(['Rihanna; Calvin Harris', 'Rihanna'])
  })

  it('sends each name, blank ones dropped', () => {
    const form = { ...formFromCandidate(FEATURED), artists: ' K/DA ;; Madison Beer; ' }
    expect(buildOverride(form).artists).toEqual(['K/DA', 'Madison Beer'])
  })

  it('sends no list for a cleared field', () => {
    const form = { ...formFromCandidate(FEATURED), album_artists: '  ' }
    expect(buildOverride(form).album_artists).toEqual([])
  })

  it('sends a cleared field as null, so the Candidate value goes too', () => {
    const form = { ...formFromCandidate(FEATURED), title: '' }
    expect(buildOverride(form).title).toBeNull()
  })
})

describe('Edit tags: Disc', () => {
  it('starts from the Candidate disc', () => {
    expect(formFromCandidate({ ...FEATURED, disc: 2 }).disc).toBe('2')
  })

  it('is blank for a Candidate with no disc', () => {
    expect(formFromCandidate(FEATURED).disc).toBe('')
  })

  it('sends a whole number as disc', () => {
    const form = { ...formFromCandidate(FEATURED), disc: ' 2 ' }
    expect(buildOverride(form).disc).toBe(2)
  })

  it('sends null when blank or not a number, so the Candidate disc goes too', () => {
    const candidate = { ...FEATURED, disc: 1 }
    expect(buildOverride({ ...formFromCandidate(candidate), disc: '' }).disc).toBeNull()
    expect(buildOverride({ ...formFromCandidate(candidate), disc: 'two' }).disc).toBeNull()
  })
})

describe('Tag comparison: Proposed cell', () => {
  const FILE = { year: 2008, track: 7, title: 'Un désert' }
  const BARE: TrackCandidate = {
    id: 'c2',
    source: 'acoustid',
    confidence: 0.9,
    fits_existing_album: false,
    title: 'Un désert',
  }

  it("shows the file's value as kept when the Candidate leaves it unset", () => {
    expect(proposedCell(FILE, BARE, 'year')).toEqual({ text: '2008 · kept', style: 'unchanged' })
    expect(proposedCell(FILE, BARE, 'track')).toEqual({ text: '7 · kept', style: 'unchanged' })
  })

  it("shows the file's year as kept when the Manual edit clears it", () => {
    const candidate = { ...BARE, year: 1999 }
    const override = buildOverride({ ...formFromCandidate(candidate), year: '' })
    expect(proposedCell(FILE, { ...candidate, ...override }, 'year').text).toBe('2008 · kept')
  })

  it("shows a disc the Library album has none of as removed, not kept", () => {
    const file = { ...FILE, disc: 1 }
    const joining = { ...BARE, disc: null, disc_cleared: true }
    expect(proposedCell(file, joining, 'disc')).toEqual({ text: '—', style: 'changed' })
    expect(proposedCell(FILE, joining, 'disc')).toEqual({ text: '—', style: 'unchanged' })
    expect(proposedCell(file, { ...joining, disc: 2 }, 'disc')).toEqual({ text: '2', style: 'changed' })
  })

  it('shows "—" for a field neither the file nor the Candidate has', () => {
    expect(proposedCell(FILE, BARE, 'album')).toEqual({ text: '—', style: 'unchanged' })
  })

  it('shows a different value as a change and an equal one as unchanged, without "kept"', () => {
    expect(proposedCell(FILE, { ...BARE, year: 2010 }, 'year')).toEqual({ text: '2010', style: 'changed' })
    expect(proposedCell(FILE, BARE, 'title')).toEqual({ text: 'Un désert', style: 'unchanged' })
  })
})
