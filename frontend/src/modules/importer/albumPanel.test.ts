import { describe, expect, it } from 'vitest'
import type { AlbumCandidate, AlbumTrack } from './api'
import { filesText, matchingText, releaseLine, trackLabel, withFileCount } from './albumPanel'

function track(disc: number, position: number, member_ids: string[] = []): AlbumTrack {
  return { disc, position, title: 't', artist: null, artists: [], length: null, member_ids }
}

describe('the album panel', () => {
  it('says how many of the files a Release holds', () => {
    expect(filesText(13, 14)).toBe('13 of 14 files')
    expect(filesText(1, 1)).toBe('1 of 1 file')
    expect(filesText(null, 14)).toBeNull()
  })

  it('numbers tracks by disc only when the Release has several', () => {
    const one = [track(1, 1), track(1, 2)]
    const two = [track(1, 1), track(2, 5)]
    expect(trackLabel(one[1], one)).toBe('2')
    expect(trackLabel(two[1], two)).toBe('2-5')
  })

  it('counts the tracks with a file', () => {
    expect(withFileCount([track(1, 1, ['a']), track(1, 2), track(1, 3, ['b', 'c'])])).toBe('2 of 3 with a file')
  })

  it('counts the files matched so far while some still match, and nothing once none are', () => {
    expect(matchingText(4, 12)).toBe('Matching 8 of 12 files')
    expect(matchingText(12, 12)).toBe('Matching 0 of 12 files')
    expect(matchingText(0, 12)).toBeNull()
  })

  it('describes a Release in one line, skipping what it lacks', () => {
    const release = {
      date: '1989-04-17',
      type: 'Album',
      country: 'GB',
      track_count: 15,
      source: 'musicbrainz',
    } as AlbumCandidate
    expect(releaseLine(release)).toBe('1989 · Album · GB · 15 tracks · MusicBrainz')
    expect(releaseLine({ ...release, date: null, country: null, source: 'library' })).toBe(
      'Album · 15 tracks · your Library',
    )
  })
})
