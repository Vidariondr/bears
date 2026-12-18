import { describe, expect, it } from 'vitest'
import { splitArtists, type ArtistSplit } from './artistSplit'

// Navidrome's default split rules (docs/navidrome-tags.md).
const NAVIDROME = [' / ', ' feat. ', ' feat ', ' ft. ', ' ft ', '; ']

/** A split as text: `[name]` per pill, join words bare, a `below` split as "value | pills". */
function shown(split: ArtistSplit | null): string | null {
  if (split === null) return null
  if (split.kind === 'below') return `${split.display} | ${split.artists.map((a) => `[${a}]`).join(' ')}`
  return split.parts.map((part) => ('artist' in part ? `[${part.artist}]` : part.join)).join(' ')
}

describe('a value with Separate artists', () => {
  it('shows each name as a pill with the join words between', () => {
    expect(shown(splitArtists('Calvin Harris feat. Rihanna', ['Calvin Harris', 'Rihanna'], NAVIDROME))).toBe(
      '[Calvin Harris] feat. [Rihanna]',
    )
  })

  it('keeps join words Navidrome would never split at', () => {
    const credit = 'K/DA, Madison Beer, (G)I-DLE & Jaira Burns'
    const names = ['K/DA', 'Madison Beer', '(G)I-DLE', 'Jaira Burns']
    expect(shown(splitArtists(credit, names, NAVIDROME))).toBe('[K/DA] , [Madison Beer] , [(G)I-DLE] & [Jaira Burns]')
  })

  it('shows the value with the pills below when the names are out of order', () => {
    expect(shown(splitArtists('Calvin Harris feat. Rihanna', ['Rihanna', 'Calvin Harris'], NAVIDROME))).toBe(
      'Calvin Harris feat. Rihanna | [Rihanna] [Calvin Harris]',
    )
  })

  it('shows them below when a name only matches part of a longer one', () => {
    expect(shown(splitArtists('Daft Punk & Pharrell Williams', ['Daft Punk', 'Pharrell'], NAVIDROME))).toBe(
      'Daft Punk & Pharrell Williams | [Daft Punk] [Pharrell]',
    )
  })

  it('shows them below when the value names someone the list leaves out', () => {
    expect(shown(splitArtists('The Weeknd feat. Daft Punk', ['Daft Punk'], NAVIDROME))).toBe(
      'The Weeknd feat. Daft Punk | [Daft Punk]',
    )
  })

  it('shows the pills alone when there is no value', () => {
    expect(shown(splitArtists('', ['Rihanna'], NAVIDROME))).toBe('[Rihanna]')
  })
})

describe('a value without Separate artists', () => {
  it("is cut by Navidrome's rules, ignoring case", () => {
    expect(shown(splitArtists('A Feat. B / C', [], NAVIDROME))).toBe('[A] Feat. [B] / [C]')
  })

  it('stays one artist when no rule matches', () => {
    expect(shown(splitArtists('Daft Punk & Pharrell Williams', [], NAVIDROME))).toBe('[Daft Punk & Pharrell Williams]')
    expect(shown(splitArtists('K/DA', [], NAVIDROME))).toBe('[K/DA]')
  })

  it('drops a separator with no artist on one side', () => {
    expect(shown(splitArtists('Rihanna; ', [], NAVIDROME))).toBe('[Rihanna]')
  })

  it('is nothing when there is no value', () => {
    expect(splitArtists('', [], NAVIDROME)).toBeNull()
  })
})
