import { splitArtists } from './artistSplit'

/** One run of an artist credit's text: an artist Navidrome will create (highlighted), or the
 * words between them. */
export type CreditPart = { text: string; artist: boolean }

/** The credit written once, each artist Navidrome will make of it marked: its Separate artists
 * when the source names them, else the credit cut by Navidrome's split `rules`. When the names
 * aren't in the credit in order, the credit stays plain (the tooltip still names them). */
export function creditParts(display: string, separate: string[], rules: string[]): CreditPart[] {
  const split = splitArtists(display, separate, rules)
  if (split === null) return []
  if (split.kind === 'below') return [{ text: split.display, artist: false }]
  // The join words keep their spacing as the credit has it: put them back between the names.
  const parts: CreditPart[] = []
  let pos = 0
  for (const part of split.parts) {
    const text = 'artist' in part ? part.artist : part.join
    const at = display.indexOf(text, pos)
    if (at > pos) parts.push({ text: display.slice(pos, at), artist: false })
    parts.push({ text, artist: 'artist' in part })
    pos = at >= 0 ? at + text.length : pos
  }
  if (pos < display.length && display.slice(pos).trim()) parts.push({ text: display.slice(pos), artist: false })
  return mergePlain(parts)
}

function mergePlain(parts: CreditPart[]): CreditPart[] {
  const merged: CreditPart[] = []
  for (const part of parts) {
    const last = merged[merged.length - 1]
    if (last && !last.artist && !part.artist) last.text += part.text
    else merged.push({ ...part })
  }
  return merged
}

/** "2 artists in Navidrome: Kavinsky, Lovefoxxx"; null for no credit. */
export function creditTooltip(display: string, separate: string[], rules: string[]): string | null {
  const split = splitArtists(display, separate, rules)
  if (split === null) return null
  const names =
    split.kind === 'below' ? split.artists : split.parts.flatMap((p) => ('artist' in p ? [p.artist] : []))
  return `${names.length} ${names.length === 1 ? 'artist' : 'artists'} in Navidrome: ${names.join(', ')}`
}
