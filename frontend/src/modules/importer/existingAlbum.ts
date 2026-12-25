import type { ExistingAlbumTrack } from './api'

type Slot = { disc?: number | null; track?: number | null }

/** One line of the Existing album's tracklist: a track it has (`clash` when it holds the number
 * this track would take), or the free `slot` this track would fill. */
export type ExistingAlbumRow = {
  key: string
  /** "5", or "2-5" once the album has several discs; "—" for a track without a number. */
  label: string
  title: string
  kind: 'track' | 'clash' | 'slot'
  filename?: string
}

const disc = (t: Slot) => t.disc ?? 1

function sameSlot(a: Slot, b: Slot): boolean {
  return a.track != null && a.track === b.track && disc(a) === disc(b)
}

/** Unnumbered tracks last, the rest by disc then track. */
function order(a: Slot, b: Slot): number {
  if (a.track == null || b.track == null) return (a.track == null ? 1 : 0) - (b.track == null ? 1 : 0)
  return disc(a) - disc(b) || a.track - b.track
}

/** The Existing album's tracks, numbered, with this track's slot marked where it would go
 * ("5. Levitating would go here"), or, when its number is taken, the track holding it flagged. */
export function existingAlbumRows(
  tracks: ExistingAlbumTrack[],
  incoming: Slot & { title?: string | null },
): ExistingAlbumRow[] {
  const multiDisc = tracks.some((t) => disc(t) !== 1) || disc(incoming) !== 1
  const label = (t: Slot) => (t.track == null ? '—' : multiDisc ? `${disc(t)}-${t.track}` : String(t.track))
  const rows: (ExistingAlbumRow & Slot)[] = tracks.map((t) => ({
    key: t.filename,
    label: label(t),
    title: t.title,
    kind: sameSlot(t, incoming) ? 'clash' : 'track',
    filename: t.filename,
    disc: t.disc,
    track: t.track,
  }))
  if (incoming.track != null && !rows.some((r) => r.kind === 'clash')) {
    rows.push({
      key: 'slot',
      label: label(incoming),
      title: `${incoming.title ?? 'This track'} would go here`,
      kind: 'slot',
      disc: incoming.disc,
      track: incoming.track,
    })
  }
  return rows.sort(order).map(({ key, label, title, kind, filename }) => ({ key, label, title, kind, filename }))
}
