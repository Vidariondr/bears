import { describe, expect, it } from 'vitest'
import { coverCredit, coverSourceLabel } from './covers'

describe('coverSourceLabel', () => {
  it('names each cover search source', () => {
    expect(coverSourceLabel('itunes')).toBe('From iTunes')
    expect(coverSourceLabel('deezer')).toBe('From Deezer')
    expect(coverSourceLabel('coverartarchive')).toBe('From Cover Art Archive')
    expect(coverSourceLabel('discogs')).toBe('From Discogs')
  })
})

describe('coverCredit', () => {
  it('credits Discogs, linked to the release page', () => {
    expect(
      coverCredit({
        source: 'discogs',
        url: 'https://i.discogs.com/a.jpeg',
        page_url: 'https://www.discogs.com/release/1-A',
      }),
    ).toEqual({ text: 'Data provided by Discogs', href: 'https://www.discogs.com/release/1-A' })
  })

  it('gives no credit for a source that asks none, or a Discogs result without its page', () => {
    expect(coverCredit({ source: 'itunes', url: 'https://x/a.jpg', page_url: 'https://x' })).toBeNull()
    expect(coverCredit({ source: 'discogs', url: 'https://i.discogs.com/a.jpeg' })).toBeNull()
  })
})
