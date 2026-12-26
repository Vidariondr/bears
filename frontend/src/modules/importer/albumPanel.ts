import type { AlbumCandidate, AlbumTrack } from './api'

const SOURCE_NAMES: Record<AlbumCandidate['source'], string> = {
  musicbrainz: 'MusicBrainz',
  deezer: 'Deezer',
  library: 'your Library',
}

/** "13 of 14 files": how many of the Incoming album's files a Release holds; null when unknown. */
export function filesText(held: number | null, total: number): string | null {
  if (held === null) return null
  return `${held} of ${total} ${total === 1 ? 'file' : 'files'}`
}

/** A track's number in the tracklist: "5", or "2-5" when the Release has several discs. */
export function trackLabel(track: AlbumTrack, tracks: AlbumTrack[]): string {
  const discs = new Set(tracks.map((t) => t.disc)).size
  return discs > 1 ? `${track.disc}-${track.position}` : String(track.position)
}

/** The Tracks heading's count: "13 of 15 with a file". */
export function withFileCount(tracks: AlbumTrack[]): string {
  return `${tracks.filter((t) => t.member_ids.length > 0).length} of ${tracks.length} with a file`
}

/** "Matching 8 of 12 files" (8 matched so far, counting up) while some members are still
 * matching; null once none are. */
export function matchingText(matching: number, total: number): string | null {
  return matching > 0 ? `Matching ${total - matching} of ${total} files` : null
}

/** An album Candidate row's second line: year · type · country · track count · source. */
export function releaseLine(release: Pick<AlbumCandidate, 'date' | 'type' | 'country' | 'track_count' | 'source'>): string {
  return [
    release.date?.slice(0, 4),
    release.type,
    release.country,
    release.track_count !== null ? `${release.track_count} tracks` : null,
    SOURCE_NAMES[release.source],
  ]
    .filter(Boolean)
    .join(' · ')
}
