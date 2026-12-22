import type { PlaylistTrack } from './api'

/** Whether a Playlist track can be picked to download: not In Library (Redownload is the
 * Library's) and not already on its way. A failed one can be picked again. */
export function pickable(track: Pick<PlaylistTrack, 'library_track_id' | 'request'>): boolean {
  if (track.library_track_id !== null) return false
  return track.request === null || track.request.status === 'failed'
}

/** "Download 3 tracks". */
export function downloadButtonLabel(count: number): string {
  return `Download ${count} ${count === 1 ? 'track' : 'tracks'}`
}
