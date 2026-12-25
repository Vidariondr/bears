import { libraryAudioUrl, type SearchTrack } from './api'
import { previewSource } from './previewSource'
import { albumPath, artistPath } from './searchUrl'
import type { TrackRow } from './TrackRows'

/** A Search track as a track row: keyed by Deezer id, the same song by `match_key`, its artist
 * and album names linking to their pages (carrying `query` for the box), previewed from the
 * Library file when In Library, else Deezer's clip by id. */
export function searchRow(track: SearchTrack, query: string): TrackRow {
  return {
    key: String(track.deezer_id),
    song: track.match_key,
    title: track.title,
    artist: track.artist.name,
    artistHref: track.artist.id === null ? undefined : artistPath(track.artist.id, query),
    album: track.album.title,
    albumHref: track.album.id === null ? undefined : albumPath(track.album.id, query),
    duration: track.duration,
    cover: track.album.cover,
    library_track_id: track.library_track_id,
    library_format: track.library_format,
    request: track.request,
    preview: previewSource(
      track,
      track.library_track_id === null ? '' : libraryAudioUrl(track.library_track_id),
      { kind: 'deezer-track', id: track.deezer_id },
    ),
  }
}
