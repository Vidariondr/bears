import { describe, expect, it } from 'vitest'
import { downloadButtonLabel, pickable, sameSongTaken, tickable, withRequests } from './picks'

const track = { library_track_id: null, request: null }

describe('which Playlist tracks can be picked to download', () => {
  it('is a track neither In Library nor already on its way', () => {
    expect(pickable(track)).toBe(true)
    expect(pickable({ ...track, library_track_id: 7 })).toBe(false)
    expect(pickable({ ...track, request: { id: 1, status: 'requested', error: null } })).toBe(false)
    expect(pickable({ ...track, request: { id: 1, status: 'arrived', error: null } })).toBe(false)
  })

  it('takes a failed one again', () => {
    expect(pickable({ ...track, request: { id: 1, status: 'failed', error: 'nothing found' } })).toBe(true)
  })
})

describe('the Download button', () => {
  it('counts the picked tracks', () => {
    expect(downloadButtonLabel(1)).toBe('Download 1 track')
    expect(downloadButtonLabel(3)).toBe('Download 3 tracks')
  })
})

describe('the same song on several rows', () => {
  const row = (key: string, song?: string) => ({ key, song, library_track_id: null, request: null })
  const rows = [
    row('1', 'pixies\nhere comes your man'),
    row('2', 'pixies\ndebaser'),
    row('3', 'pixies\nhere comes your man'),
    row('4'),
  ]

  it('a tick on one copy takes the others out of reach', () => {
    expect([...sameSongTaken(rows, new Set(['1']))]).toEqual(['3'])
    expect([...sameSongTaken(rows, new Set(['3']))]).toEqual(['1'])
    expect([...sameSongTaken(rows, new Set(['2']))]).toEqual([])
    expect([...sameSongTaken(rows, new Set())]).toEqual([])
  })

  it('rows without a song (Playlist rows) never block each other', () => {
    expect([...sameSongTaken([row('a'), row('b')], new Set(['a']))]).toEqual([])
  })

  it('tick all ticks one copy of each song', () => {
    expect(tickable(rows).map((r) => r.key)).toEqual(['1', '2', '4'])
  })

  it('tick all leaves out what is not pickable', () => {
    expect(tickable([{ ...row('1', 's'), library_track_id: 5 }, row('2', 's')]).map((r) => r.key)).toEqual(['2'])
  })

  it('a request shows on every copy of its song', () => {
    const requested = { id: 9, status: 'requested' as const, error: null }
    const tracks = [
      { deezer_id: 1, match_key: 'a', request: null },
      { deezer_id: 2, match_key: 'b', request: null },
      { deezer_id: 3, match_key: 'a', request: null },
    ]
    expect(withRequests(tracks, [{ match_key: 'a', request: requested }]).map((t) => t.request)).toEqual([
      requested,
      null,
      requested,
    ])
  })
})
