import type { DownloadState } from '../../shared/downloadState'

/** Whether a track row can be picked to download: not In Library (Redownload is the Library's)
 * and not already on its way. A failed one can be picked again. */
export function pickable(track: { library_track_id: number | null; request: DownloadState | null }): boolean {
  if (track.library_track_id !== null) return false
  return track.request === null || track.request.status === 'failed'
}

/** "Download 3 tracks". */
export function downloadButtonLabel(count: number): string {
  return `Download ${count} ${count === 1 ? 'track' : 'tracks'}`
}
