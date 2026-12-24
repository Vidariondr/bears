import { describe, expect, it } from 'vitest'
import { playsLibraryFile, previewSource } from './previewSource'

describe('which preview a Playlist track plays', () => {
  it('is the Library file of an In Library track', () => {
    expect(playsLibraryFile({ library_track_id: 7, library_format: 'flac' })).toBe(true)
    expect(playsLibraryFile({ library_track_id: 7, library_format: 'mp3' })).toBe(true)
  })

  it("is Deezer's clip when the Library file is one a browser can't play", () => {
    expect(playsLibraryFile({ library_track_id: 7, library_format: 'aiff' })).toBe(false)
    expect(playsLibraryFile({ library_track_id: 7, library_format: 'AIF' })).toBe(false)
  })

  it("is Deezer's clip for a track not in the Library", () => {
    expect(playsLibraryFile({ library_track_id: null, library_format: null })).toBe(false)
  })
})

describe('where a track row plays its preview from', () => {
  const clip = { kind: 'playlist-track', id: 12 } as const

  it('is the Library file of an In Library track a browser can play', () => {
    expect(previewSource({ library_track_id: 7, library_format: 'flac' }, '/file/12', clip)).toEqual({
      kind: 'library',
      src: '/file/12',
      format: 'flac',
    })
  })

  it("is Deezer's clip otherwise", () => {
    expect(previewSource({ library_track_id: 7, library_format: 'aiff' }, '/file/12', clip)).toEqual(clip)
    expect(previewSource({ library_track_id: null, library_format: null }, '/file/12', clip)).toEqual(clip)
  })

  it("can be Deezer's clip of a Deezer track", () => {
    const byId = { kind: 'deezer-track', id: 3135556 } as const
    expect(previewSource({ library_track_id: null, library_format: null }, '/file/1', byId)).toEqual(byId)
  })
})
