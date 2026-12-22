import { describe, expect, it } from 'vitest'
import { playsLibraryFile } from './previewSource'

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
