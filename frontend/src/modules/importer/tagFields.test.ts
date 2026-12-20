import { describe, expect, it } from 'vitest'
import type { TrackCandidate } from './api'
import { buildOverride, formFromCandidate } from './tagFields'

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

describe('Edit manually', () => {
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

describe('Edit manually: Disc', () => {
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
