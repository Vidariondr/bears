import type { IncomingAlbum, PendingImport } from './api'

/** An Incoming album's box in the list: its members still in the list, in the album's order. */
export type AlbumBox = { id: string; folder: string | null; members: PendingImport[] }

export type IncomingGroups = {
  albums: AlbumBox[]
  /** Everything not in an Incoming album box, in the order given. */
  singles: PendingImport[]
  /** Every track in the order the list shows them: album members first, then single tracks. */
  shown: PendingImport[]
}

/**
 * Splits the ordered Incoming tracks into one box per Incoming album and the single tracks. An
 * Incoming album with fewer than 2 members in `tracks` (of 2 or more listed) shows them under
 * Single tracks.
 */
export function groupIncoming(tracks: PendingImport[], albums: IncomingAlbum[]): IncomingGroups {
  const byId = new Map(tracks.map((t) => [t.id, t]))
  const boxes: AlbumBox[] = []
  const boxed = new Set<string>()
  for (const album of albums) {
    const members = album.member_ids.flatMap((id) => byId.get(id) ?? [])
    // The backend lists an album with one member only while an Accept album of it is unfinished.
    if (members.length === 0 || members.length < Math.min(2, album.member_ids.length)) continue
    boxes.push({ id: album.id, folder: album.folder, members })
    for (const m of members) boxed.add(m.id)
  }
  const singles = tracks.filter((t) => !boxed.has(t.id))
  return { albums: boxes, singles, shown: [...boxes.flatMap((b) => b.members), ...singles] }
}

/** The ticked single tracks Review as an album would group, in list order: ones still single
 * and not requested (a requested file already knows where it goes). */
export function pickedSingles(ticked: string[], singles: PendingImport[]): string[] {
  const picked = new Set(ticked)
  return singles.filter((t) => picked.has(t.id) && !t.requested).map((t) => t.id)
}

/** An Incoming album box's heading: its folder's own name and path, or, grouped by hand, its
 * first member's album tag. */
export function albumHeading(album: AlbumBox): { name: string; where: string } {
  if (album.folder) {
    return { name: album.folder.split('/').pop() || album.folder, where: `${album.folder}/` }
  }
  const tag = album.members[0]?.existing_tags?.album
  return { name: tag ? String(tag) : 'Incoming album', where: 'grouped by hand' }
}
