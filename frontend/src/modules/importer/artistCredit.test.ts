import { describe, expect, it } from 'vitest'
import { creditParts, creditTooltip } from './artistCredit'

const NAVIDROME = [' / ', ' feat. ', ' feat ', ' ft. ', ' ft ', '; ']

/** The credit as text: `[name]` per highlighted artist. */
function shown(display: string, separate: string[], rules = NAVIDROME): string {
  return creditParts(display, separate, rules)
    .map((p) => (p.artist ? `[${p.text}]` : p.text))
    .join('')
}

describe('an artist credit', () => {
  it('highlights each of its Separate artists inside the credit, written once', () => {
    expect(shown('Kavinsky & Lovefoxxx', ['Kavinsky', 'Lovefoxxx'])).toBe('[Kavinsky] & [Lovefoxxx]')
  })

  it('is one artist when Navidrome won\'t split it and the source names none', () => {
    expect(shown('Kavinsky & Lovefoxxx', [])).toBe('[Kavinsky & Lovefoxxx]')
  })

  it('is cut by the split rules when the source names none', () => {
    expect(shown('Calvin Harris feat. Rihanna', [])).toBe('[Calvin Harris] feat. [Rihanna]')
  })

  it('keeps the credit plain when its names are not in it in order', () => {
    expect(shown('Calvin Harris feat. Rihanna', ['Rihanna', 'Calvin Harris'])).toBe('Calvin Harris feat. Rihanna')
  })

  it('says how many artists Navidrome makes of it, and who', () => {
    expect(creditTooltip('Kavinsky & Lovefoxxx', ['Kavinsky', 'Lovefoxxx'], NAVIDROME)).toBe(
      '2 artists in Navidrome: Kavinsky, Lovefoxxx',
    )
    expect(creditTooltip('Kavinsky & Lovefoxxx', [], NAVIDROME)).toBe('1 artist in Navidrome: Kavinsky & Lovefoxxx')
    expect(creditTooltip('Calvin Harris feat. Rihanna', ['Rihanna', 'Calvin Harris'], NAVIDROME)).toBe(
      '2 artists in Navidrome: Rihanna, Calvin Harris',
    )
  })

  it('has nothing to say about an empty credit', () => {
    expect(creditParts('', [], NAVIDROME)).toEqual([])
    expect(creditTooltip('', [], NAVIDROME)).toBeNull()
  })
})
