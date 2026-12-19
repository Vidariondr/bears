import { describe, expect, it } from 'vitest'
import type { LibraryTrack, ReleasePreview, ReleaseResult } from './api'
import { previewPairs, resultDetails } from './findRelease'

function result(overrides: Partial<ReleaseResult>): ReleaseResult {
  return {
    source: 'musicbrainz',
    release_id: 'x',
    url: '',
    title: 'Doolittle',
    artist: 'Pixies',
    date: null,
    country: null,
    format: null,
    track_count: null,
    status: null,
    type: null,
    ...overrides,
  }
}

describe('a search result’s details line', () => {
  it('lists date, country, format, track count, status and source', () => {
    const mb = result({ date: '1989-04-17', country: 'GB', format: 'CD', track_count: 15, status: 'Official' })

    expect(resultDetails(mb)).toBe('1989-04-17 · GB · CD · 15 tracks · Official · MusicBrainz')
  })

  it('leaves out what the source doesn’t give', () => {
    expect(resultDetails(result({ source: 'deezer', track_count: 1, type: 'album' }))).toBe('1 track · Deezer')
  })
})

function track(id: number, title: string): LibraryTrack {
  return { id, disc: 1, track: id, title, artist: null, artist_names: [], length: 1, format: 'mp3', folder: '', pending_move: false, download: null }
}

describe('the preview’s pairing', () => {
  it('puts each release track next to the file that is it, and lists files not on the Release', () => {
    const tracks = [track(1, 'One'), track(2, 'Two'), track(3, 'Demo')]
    const preview = {
      tracks: [
        { disc: 1, position: 1, title: 'One', artist: null, length: 1, track_id: 1 },
        { disc: 1, position: 2, title: 'Two', artist: null, length: 1, track_id: 2 },
        { disc: 1, position: 3, title: 'Three', artist: null, length: 1, track_id: null },
      ],
      unmatched_track_ids: [3],
    } as Pick<ReleasePreview, 'tracks' | 'unmatched_track_ids'>

    const pairs = previewPairs(preview, tracks)

    expect(pairs.rows.map((r) => [r.release.title, r.file?.title ?? null])).toEqual([
      ['One', 'One'],
      ['Two', 'Two'],
      ['Three', null],
    ])
    expect(pairs.notOnRelease.map((t) => t.title)).toEqual(['Demo'])
    expect(pairs.missing).toBe(1)
  })
})
