import { describe, expect, it } from 'vitest'
import { albumPath, searchAlbumId, searchPath, searchQuery } from './searchUrl'

describe('searchPath', () => {
  it('puts the trimmed query in the URL', () => {
    expect(searchPath('  pixies  ')).toBe('/discovery/search?q=pixies')
  })

  it('encodes what a URL cannot hold as is', () => {
    expect(searchPath('AC/DC & Sigur Rós?')).toBe('/discovery/search?q=AC%2FDC+%26+Sigur+R%C3%B3s%3F')
  })

  it('is null for nothing to search', () => {
    expect(searchPath('   ')).toBeNull()
  })
})

describe('searchQuery', () => {
  it('reads the query back from a search URL', () => {
    expect(searchQuery('/discovery/search', '?q=AC%2FDC+%26+Sigur+R%C3%B3s%3F')).toBe('AC/DC & Sigur Rós?')
  })

  it('is empty on the Discovery home', () => {
    expect(searchQuery('/discovery', '?q=pixies')).toBe('')
  })

  it('is empty for a search URL without a query', () => {
    expect(searchQuery('/discovery/search', '')).toBe('')
    expect(searchQuery('/discovery/search', '?q=%20%20')).toBe('')
  })
})

describe('albumPath', () => {
  it('opens a Deezer album, keeping the query the box holds', () => {
    expect(albumPath(106387, 'pixies & co')).toBe('/discovery/album/106387?q=pixies+%26+co')
  })

  it('has no query when the box is empty', () => {
    expect(albumPath(106387, '  ')).toBe('/discovery/album/106387')
  })
})

describe('on an album page', () => {
  it('the box still holds the query', () => {
    expect(searchQuery('/discovery/album/106387', '?q=pixies')).toBe('pixies')
  })

  it('the album is the Deezer id in the path', () => {
    expect(searchAlbumId('/discovery/album/106387')).toBe(106387)
  })

  it('there is no album anywhere else', () => {
    expect(searchAlbumId('/discovery/search')).toBeNull()
    expect(searchAlbumId('/discovery/album/abc')).toBeNull()
    expect(searchAlbumId('/discovery/playlists/3')).toBeNull()
  })
})
