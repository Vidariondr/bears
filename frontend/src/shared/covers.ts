import { apiGet } from './api'

/** What every module's Change cover modal shares: the cover search's answer, a link pick, the
 * size cap, and how a cover's source is named. */

/** An album cover a cover search found; picking it is a `LinkPick`. */
export type CoverSearchResult = {
  /** "itunes" | "deezer" | "coverartarchive" | "discogs" (only with a Discogs token) */
  source: string
  url: string
  artist?: string | null
  album?: string | null
  /** The release's own page at the source (Discogs results only), for `coverCredit`. */
  page_url?: string | null
}

/** The credit a cover search tile must show for its source: Discogs' terms want "Data provided
 * by Discogs" linked to the release's discogs.com page (launch 07); a result without its page
 * keeps the credit, unlinked (`href` null). Null for the others. */
export function coverCredit(
  result: CoverSearchResult,
): { text: string; href: string | null } | null {
  if (result.source === 'discogs') {
    return { text: 'Data provided by Discogs', href: result.page_url ?? null }
  }
  return null
}

/** A cover search's answer. `failed` names the sources that couldn't be searched; the others'
 * results are still there. */
export type CoverSearchAnswer = { results: CoverSearchResult[]; failed: string[] }

/** An image link to use as the cover: a cover search result (`source` its service) or a pasted
 * link (`source` "url"). The server downloads and checks it. */
export type LinkPick = { kind: 'url'; url: string; source: string }

/** The size cap on a cover image; the server (bears.core.covers.MAX_COVER_MB) enforces it and its
 * 422 says so. */
export const MAX_COVER_MB = 20

// Candidate source -> where its cover comes from, as the caption names it. Cover tiles and
// captions name the service on purpose (CODING_STANDARDS.md).
const COVER_SOURCE_LABELS: Record<string, string> = {
  itunes: 'iTunes',
  deezer: 'Deezer',
  musicbrainz: 'Cover Art Archive',
  'acoustid+musicbrainz': 'Cover Art Archive',
  coverartarchive: 'Cover Art Archive',
  discogs: 'Discogs',
}

// Plain words for where a cover sits; the glossary's Embedded cover and Folder cover.
export const INSIDE_THE_FILE = 'Inside the file'
export const IN_THE_ALBUM_FOLDER = 'In the album folder'
// An Incoming album's own folder in the import folder, its `cover.jpg` and the like.
export const IN_THE_DROPPED_FOLDER = 'In the dropped folder'

/** How a caption or a Change cover tile names where a cover comes from: a Candidate source
 * ("From iTunes"), or a Chosen cover's "embedded" / "folder" / link source. */
export function coverSourceLabel(source: string): string {
  if (source === 'embedded') return INSIDE_THE_FILE
  if (source === 'folder') return IN_THE_ALBUM_FOLDER
  if (source === 'dropped') return IN_THE_DROPPED_FOLDER
  if (source === 'url') return 'From a link'
  if (source === 'upload') return 'Uploaded'
  return `From ${COVER_SOURCE_LABELS[source] ?? source}`
}

/** Cover art mode (GLOSSARY.md): where Bears keeps cover art, a cover in each file ("embedded")
 * or a Folder cover beside them ("file"). */
export type CoverArtMode = 'embedded' | 'file'

export async function getCoverArtMode(): Promise<CoverArtMode> {
  const all = await apiGet<Record<string, string>>('/settings')
  return all['library.cover_art_mode'] === 'file' ? 'file' : 'embedded'
}
