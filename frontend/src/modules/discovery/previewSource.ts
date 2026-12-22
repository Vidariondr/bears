import { isPreviewable } from '../../shared/formats'
import type { PlaylistTrack } from './api'

/** Whether a track's preview is its Library file: it's In Library and the file is one a browser
 * can play. Otherwise (not in the Library, or an AIFF file) it's Deezer's 30-second clip. */
export function playsLibraryFile(track: Pick<PlaylistTrack, 'library_track_id' | 'library_format'>): boolean {
  if (track.library_track_id === null || track.library_format === null) return false
  return isPreviewable(`library.${track.library_format}`)
}
