import { isPreviewable } from '../../shared/formats'

/** Deezer's 30-second clip of a track, looked up at play time (its URL expires): by Playlist
 * track (the server searches Deezer by its artist + title) or by the track's Deezer id. */
export type DeezerClip = { kind: 'playlist-track'; id: number } | { kind: 'deezer-track'; id: number }

/** What a track row's ▶ plays: its Library file, or Deezer's clip. */
export type PreviewSource = { kind: 'library'; src: string; format: string } | DeezerClip

type LibraryFields = { library_track_id: number | null; library_format: string | null }

/** Whether a track's preview is its Library file: it's In Library and the file is one a browser
 * can play. Otherwise (not in the Library, or an AIFF file) it's Deezer's 30-second clip. */
export function playsLibraryFile(track: LibraryFields): boolean {
  if (track.library_track_id === null || track.library_format === null) return false
  return isPreviewable(`library.${track.library_format}`)
}

/** A row's preview: `libraryFile` (the URL streaming its Library file) when it plays its Library
 * file, else `clip`. */
export function previewSource(track: LibraryFields, libraryFile: string, clip: DeezerClip): PreviewSource {
  if (!playsLibraryFile(track) || track.library_format === null) return clip
  return { kind: 'library', src: libraryFile, format: track.library_format }
}
