/** A piece of an Artist / Album artist value as shown: a name the user can click to filter by
 * that artist, or plain text around it. */
export type ArtistLink = { name: string } | { text: string }

/** `display` with each of `names` (the artists Navidrome makes of it, from the API) made a link.
 * When the names don't all stand in the value in order (Separate artists set by hand), the value
 * shows as it is with the names after it in brackets. */
export function artistLinks(display: string | null, names: string[]): ArtistLink[] {
  if (!display) return names.flatMap((name, i) => (i ? [{ text: ', ' }, { name }] : [{ name }]))
  const parts: ArtistLink[] = []
  let pos = 0
  for (const name of names) {
    const at = display.indexOf(name, pos)
    if (at < 0) return [{ text: display }, { text: ' (' }, ...artistLinks(null, names), { text: ')' }]
    if (at > pos) parts.push({ text: display.slice(pos, at) })
    parts.push({ name })
    pos = at + name.length
  }
  if (pos < display.length) parts.push({ text: display.slice(pos) })
  return parts
}
