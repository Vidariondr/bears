import { describe, expect, it } from 'vitest'
import type { LibraryTrack, ReleaseTrack } from './api'
import { trackCount, withMissingTracks } from './releaseRows'

function track(id: number, disc: number | null, number: number | null): LibraryTrack {
  return { id, disc, track: number, title: `T${id}`, artist: null, artist_names: [], length: 1, format: 'mp3', folder: '', pending_move: false, download: null }
}

function releaseTrack(disc: number, position: number, trackId: number | null): ReleaseTrack {
  return { disc, position, title: `R${disc}-${position}`, artist: null, length: 1, track_id: trackId, release_track_id: null, download: null }
}

function shape(rows: ReturnType<typeof withMissingTracks>): string[] {
  return rows.map((row) => (row.kind === 'track' ? `track ${row.track.id}` : `missing ${row.missing.title}`))
}

describe('Missing tracks among the album tracks', () => {
  it('slot into their disc and track-number place', () => {
    const tracks = [track(1, 1, 1), track(3, 1, 3), track(4, 2, 1)]
    const release = [
      releaseTrack(1, 1, 1),
      releaseTrack(1, 2, null),
      releaseTrack(1, 3, 3),
      releaseTrack(2, 1, 4),
      releaseTrack(2, 2, null),
    ]

    expect(shape(withMissingTracks(tracks, release))).toEqual([
      'track 1',
      'missing R1-2',
      'track 3',
      'track 4',
      'missing R2-2',
    ])
  })

  it('treat a track with no disc tag as disc 1 and keep tracks the Release lacks', () => {
    const tracks = [track(1, null, 1), track(9, null, 7)]
    const release = [releaseTrack(1, 1, 1), releaseTrack(1, 2, null)]

    expect(shape(withMissingTracks(tracks, release))).toEqual(['track 1', 'missing R1-2', 'track 9'])
  })

  it('are none without a tracklist', () => {
    expect(shape(withMissingTracks([track(1, 1, 1)], null))).toEqual(['track 1'])
  })
})

describe('the tracks column', () => {
  const album = { track_count: 12, release_track_count: 14, missing_count: 2 }

  it('is have/total against a cached tracklist, flagged when tracks are missing', () => {
    expect(trackCount(album)).toEqual({ text: '12/14', missing: true })
    expect(trackCount({ ...album, missing_count: 0 })).toEqual({ text: '14/14', missing: false })
  })

  it('is the plain count when nothing is cached', () => {
    expect(trackCount({ track_count: 12, release_track_count: null, missing_count: null })).toEqual({
      text: '12',
      missing: false,
    })
  })
})
