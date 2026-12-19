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
