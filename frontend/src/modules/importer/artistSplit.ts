import { useEffect, useState } from 'react'
import { getImporterStatus } from './api'

/** One piece of an Artist / Album artist value: an artist Navidrome will create, or the join
 * words between two of them ("feat.", "/"). */
export type ArtistPart = { artist: string } | { join: string }

/** How the Proposed cell shows the artists Navidrome will make of a value: `inline`, the value
 * itself cut into artists and join words; or `below`, the value as typed with the Separate artists
 * under it, when they don't make it up in order (only after hand-editing). */
export type ArtistSplit =
  | { kind: 'inline'; parts: ArtistPart[] }
  | { kind: 'below'; display: string; artists: string[] }

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

/** The artists Navidrome will create from a display string and its Separate artists: the list when
 * there is one, else the string cut by Navidrome's split `rules` (matched ignoring case, each part
 * trimmed, empty ones dropped: Navidrome's own behavior). Null when there's no value at all. */
export function splitArtists(display: string, separate: string[], rules: string[]): ArtistSplit | null {
  if (separate.length > 0) {
    if (!display) return { kind: 'inline', parts: separate.map((artist) => ({ artist })) }
    // Inline only when the names cover the value: each found whole and in order, with nothing
    // but join words between them and nothing before the first or after the last.
    const below: ArtistSplit = { kind: 'below', display, artists: separate }
    const parts: ArtistPart[] = []
    let pos = 0
    for (const artist of separate) {
      const at = indexOfWhole(display, artist, pos)
      if (at < 0 || (pos === 0 && display.slice(0, at).trim())) return below
      pushJoin(parts, display.slice(pos, at))
      parts.push({ artist })
      pos = at + artist.length
    }
    if (display.slice(pos).trim()) return below
    return { kind: 'inline', parts }
  }
  if (!display) return null
  const separators = rules.filter((rule) => rule !== '').map(escapeRegExp)
  if (separators.length === 0) return { kind: 'inline', parts: [{ artist: display.trim() }] }
  const parts: ArtistPart[] = []
  let pos = 0
  for (const match of display.matchAll(new RegExp(separators.join('|'), 'gi'))) {
    pushArtist(parts, display.slice(pos, match.index))
    pushJoin(parts, match[0])
    pos = match.index + match[0].length
  }
  pushArtist(parts, display.slice(pos))
  // A separator at either end has no artist on its other side: it isn't a join.
  while (parts.length > 0 && 'join' in parts[0]) parts.shift()
  while (parts.length > 0 && 'join' in parts[parts.length - 1]) parts.pop()
  return { kind: 'inline', parts }
}

// Letters and digits: a name found inside a longer word ("Pharrell" in "Pharrells") isn't it.
const WORD_CHAR = /[\p{L}\p{N}]/u

/** Where `name` first stands as a whole in `text` from `from` on (no letter or digit right
 * before or after it); -1 if nowhere. */
function indexOfWhole(text: string, name: string, from: number): number {
  for (let at = text.indexOf(name, from); at >= 0; at = text.indexOf(name, at + 1)) {
    const before = text[at - 1] ?? ''
    const after = text[at + name.length] ?? ''
    if (!WORD_CHAR.test(before) && !WORD_CHAR.test(after)) return at
  }
  return -1
}

function pushArtist(parts: ArtistPart[], text: string) {
  const artist = text.trim()
  if (artist) parts.push({ artist })
}

function pushJoin(parts: ArtistPart[], text: string) {
  const join = text.trim()
  if (join) parts.push({ join })
}

// Asked once per page load: the rules only change with Bears' own configuration.
let rulesRequest: Promise<string[]> | null = null

/** Navidrome's artist split rules as Bears mirrors them (`BEARS_NAVIDROME_ARTIST_SPLIT`); null
 * until they've loaded, or if they couldn't be. */
export function useArtistSplitRules(): string[] | null {
  const [rules, setRules] = useState<string[] | null>(null)
  useEffect(() => {
    let live = true
    rulesRequest ??= getImporterStatus().then((s) => s.artist_split)
    rulesRequest
      .then((loaded) => {
        if (live) setRules(loaded)
      })
      .catch(() => {
        rulesRequest = null // try again next time
      })
    return () => {
      live = false
    }
  }, [])
  return rules
}
