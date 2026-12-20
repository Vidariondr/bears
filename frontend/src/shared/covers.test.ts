import { describe, expect, it } from 'vitest'
import { coverSourceLabel } from './covers'

describe('coverSourceLabel', () => {
  it('names each cover search source', () => {
    expect(coverSourceLabel('itunes')).toBe('From iTunes')
    expect(coverSourceLabel('deezer')).toBe('From Deezer')
    expect(coverSourceLabel('coverartarchive')).toBe('From Cover Art Archive')
    expect(coverSourceLabel('discogs')).toBe('From Discogs')
  })
})
