import type { DownloadState } from '../../shared/downloadState'

/** Whether a track row can be picked to download: not In Library (Redownload is the Library's)
 * and not already on its way. A failed one can be picked again. */
export function pickable(track: { library_track_id: number | null; request: DownloadState | null }): boolean {
  if (track.library_track_id !== null) return false
  return track.request === null || track.request.status === 'failed'
}

type SongRow = { key: string; song?: string; library_track_id: number | null; request: DownloadState | null }

/** The rows that can't be ticked because another copy of the same song (same `song`: the
 * server's normalised artist + title) is ticked. Rows without a `song` never block others. */
export function sameSongTaken(rows: { key: string; song?: string }[], picked: ReadonlySet<string>): ReadonlySet<string> {
  const taken = new Set(rows.filter((row) => row.song !== undefined && picked.has(row.key)).map((row) => row.song))
  return new Set(rows.filter((row) => row.song !== undefined && !picked.has(row.key) && taken.has(row.song)).map((row) => row.key))
}

/** What "Tick all not in Library" ticks: every pickable row, one copy of each song. */
export function tickable<T extends SongRow>(rows: T[]): T[] {
  const seen = new Set<string>()
  return rows.filter((row) => {
    if (!pickable(row)) return false
    if (row.song === undefined) return true
    if (seen.has(row.song)) return false
    seen.add(row.song)
    return true
  })
}

/** The tracks with each just-requested song's request on every copy of it (by `match_key`). */
export function withRequests<T extends { match_key: string; request: DownloadState | null }>(
  tracks: T[],
  requested: { match_key: string; request: DownloadState | null }[],
): T[] {
  const bySong = new Map(requested.map((track) => [track.match_key, track.request]))
  return tracks.map((track) => (bySong.has(track.match_key) ? { ...track, request: bySong.get(track.match_key) ?? null } : track))
}

/** "Download 3 tracks". */
export function downloadButtonLabel(count: number): string {
  return `Download ${count} ${count === 1 ? 'track' : 'tracks'}`
}
