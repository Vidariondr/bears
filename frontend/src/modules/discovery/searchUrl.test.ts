import { describe, expect, it } from 'vitest'
import { searchPath, searchQuery } from './searchUrl'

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
