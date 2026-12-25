import { describe, expect, it } from 'vitest'
import type { AlbumAccept, AlbumTrack, HandledAlbum } from './api'
import { acceptButtonText, handledAlbumText, placementOf, trackOptions } from './albumActions'

function track(disc: number, position: number, title: string, member_ids: string[] = []): AlbumTrack {
  return { disc, position, title, artist: null, artists: [], length: null, member_ids }
}

function handled(action: HandledAlbum['action'], tracks: number, total: number): HandledAlbum {
  return { id: 'a1', action, album: 'Doolittle', tracks, total, member_ids: [], handled_at: '' }
}

describe('acting on an Incoming album', () => {
  it('offers Not on this Release, then every track by its number', () => {
    expect(trackOptions([track(1, 1, 'Debaser'), track(1, 2, 'Tame')])).toEqual([
      { key: null, label: 'Not on this Release' },
      { key: '1-1', label: '1. Debaser' },
      { key: '1-2', label: '2. Tame' },
    ])
    expect(trackOptions([track(1, 1, 'Debaser'), track(2, 1, 'Tame')]).map((o) => o.label)).toEqual([
      'Not on this Release',
      '1-1. Debaser',
      '2-1. Tame',
    ])
  })

  it('knows which track a file is on', () => {
    const tracks = [track(1, 1, 'Debaser', ['p1']), track(1, 2, 'Tame', ['p2', 'p3'])]
    expect(placementOf('p3', tracks)).toBe('1-2')
    expect(placementOf('p9', tracks)).toBeNull()
  })

  it('names the Accept button by what it will do', () => {
    expect(acceptButtonText(null, false)).toBe('Accept album')
    expect(acceptButtonText(null, true)).toBe('Replace anyway')
    const running: AlbumAccept = { status: 'running', done: 4, total: 14, error: null, warnings: [] }
    expect(acceptButtonText(running, false)).toBe('Adding 5 of 14…')
    const failed: AlbumAccept = { status: 'failed', done: 8, total: 14, error: 'x', warnings: [] }
    expect(acceptButtonText(failed, false)).toBe('Try again')
  })

  it('says how much of an Incoming album went in', () => {
    expect(handledAlbumText(handled('accepted', 8, 14))).toBe('Accepted Doolittle, 8 of 14 tracks')
    expect(handledAlbumText(handled('accepted', 12, 12))).toBe('Accepted Doolittle, 12 tracks')
    expect(handledAlbumText(handled('rejected', 1, 1))).toBe('Rejected Doolittle, 1 track')
  })
})
