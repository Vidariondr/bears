import type { LibraryAlbum, LibraryTrack, ReleaseSource, ReleaseTrack } from './api'

export const RELEASE_SOURCE_NAMES: Record<ReleaseSource, string> = { musicbrainz: 'MusicBrainz', deezer: 'Deezer' }

export type AlbumRow = { kind: 'track'; track: LibraryTrack } | { kind: 'missing'; missing: ReleaseTrack }

/** The album's tracks with the Release's Missing tracks in their disc and track-number place (a
 * track with no disc tag counts as disc 1, as when matching). Tracks without a number keep the
 * server's order at the top of their disc. */
export function withMissingTracks(tracks: LibraryTrack[], release: ReleaseTrack[] | null): AlbumRow[] {
  const rows: { row: AlbumRow; disc: number; position: number; order: number }[] = tracks.map((track, order) => ({
    row: { kind: 'track', track },
    disc: track.disc ?? 1,
    position: track.track ?? 0,
    order,
  }))
  for (const missing of release ?? []) {
    if (missing.track_id !== null) continue
    rows.push({ row: { kind: 'missing', missing }, disc: missing.disc, position: missing.position, order: rows.length })
  }
  rows.sort((a, b) => a.disc - b.disc || a.position - b.position || a.order - b.order)
  return rows.map((r) => r.row)
}

/** The album table's tracks column: `have/total` against a cached tracklist, else the count. */
export function trackCount(
  album: Pick<LibraryAlbum, 'track_count' | 'release_track_count' | 'missing_count'>,
): { text: string; missing: boolean } {
  if (album.release_track_count === null || album.missing_count === null) {
    return { text: String(album.track_count), missing: false }
  }
  const have = album.release_track_count - album.missing_count
  return { text: `${have}/${album.release_track_count}`, missing: album.missing_count > 0 }
}
