import { describe, expect, it } from 'vitest'
import { existingAlbumRows } from './existingAlbum'

const track = (n: number, title: string, disc?: number) => ({ track: n, disc, title, filename: `${n} - ${title}.flac` })

const nostalgia = [
  track(1, 'Future Nostalgia'),
  track(2, "Don't Start Now"),
  track(3, 'Cool'),
  track(4, 'Physical'),
  track(6, 'Hallucinate'),
]

describe('the Existing album as a numbered tracklist', () => {
  it('marks the free slot this track would fill, in its place', () => {
    const rows = existingAlbumRows(nostalgia, { title: 'Levitating', track: 5, disc: 1 })
    expect(rows.map((r) => `${r.label}. ${r.title}`)).toEqual([
      '1. Future Nostalgia',
      "2. Don't Start Now",
      '3. Cool',
      '4. Physical',
      '5. Levitating would go here',
      '6. Hallucinate',
    ])
    expect(rows.map((r) => r.kind)).toEqual(['track', 'track', 'track', 'track', 'slot', 'track'])
  })

  it('flags a taken number on the track holding it, with no slot', () => {
    const rows = existingAlbumRows(nostalgia, { title: 'Cool (Remix)', track: 3, disc: 1 })
    expect(rows).toHaveLength(5)
    expect(rows.filter((r) => r.kind === 'clash').map((r) => r.title)).toEqual(['Cool'])
  })

  it('numbers disc-track once the album has several discs', () => {
    const rows = existingAlbumRows([track(1, 'One', 1), track(1, 'Uno', 2)], { title: 'Dos', track: 2, disc: 2 })
    expect(rows.map((r) => `${r.label}. ${r.title}`)).toEqual(['1-1. One', '2-1. Uno', '2-2. Dos would go here'])
  })

  it('has no slot when the track has no number', () => {
    const rows = existingAlbumRows(nostalgia, { title: 'Levitating', track: null })
    expect(rows.map((r) => r.kind)).not.toContain('slot')
  })
})
