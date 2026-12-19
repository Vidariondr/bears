import type { LibraryTrack, ReleasePreview, ReleaseResult, ReleaseTrack } from './api'
import { RELEASE_SOURCE_NAMES } from './releaseRows'

/** A Find Release result's second line: "1989-04-17 · GB · CD · 15 tracks · Official · MusicBrainz". */
export function resultDetails(result: ReleaseResult): string {
  const tracks =
    result.track_count === null ? null : `${result.track_count} ${result.track_count === 1 ? 'track' : 'tracks'}`
  return [result.date, result.country, result.format, tracks, result.status, RELEASE_SOURCE_NAMES[result.source]]
    .filter(Boolean)
    .join(' · ')
}

export type PreviewPairs = {
  /** Each release track with the album's file that is it (null: a Missing track it would add). */
  rows: { release: ReleaseTrack; file: LibraryTrack | null }[]
  /** The album's files that aren't on the Release. */
  notOnRelease: LibraryTrack[]
  missing: number
}

/** The preview's tracklist next to the album's files. */
export function previewPairs(
  preview: Pick<ReleasePreview, 'tracks' | 'unmatched_track_ids'>,
  tracks: LibraryTrack[],
): PreviewPairs {
  const byId = new Map(tracks.map((t) => [t.id, t]))
  const rows = preview.tracks.map((release) => ({
    release,
    file: release.track_id === null ? null : (byId.get(release.track_id) ?? null),
  }))
  const notOnRelease = preview.unmatched_track_ids.flatMap((id) => byId.get(id) ?? [])
  return { rows, notOnRelease, missing: rows.filter((r) => r.release.track_id === null).length }
}
