import { apiDelete, apiGet, apiPost, apiPut } from '../../shared/api'
import type { DownloadState } from '../../shared/downloadState'
import type { DeezerClip } from './previewSource'

/** A Playlist series: `series` is its key ("weekly-exploration", "weekly-jams", "daily-jams"). */
export type SeriesInfo = {
  series: string
  name: string
  blurb: string
}

/** A Playlist as its card shows it. */
export type PlaylistCard = {
  id: number
  mbid: string
  series: string
  /** When ListenBrainz made it (ISO, UTC). */
  date: string
  /** Not opened yet. */
  new: boolean
  track_count: number
  /** How many of its tracks the Library has (worked out on each load). */
  in_library: number
  /** Up to 4 distinct cover thumbnails, from its first tracks. */
  covers: string[]
}

export type SeriesRow = SeriesInfo & { playlists: PlaylistCard[] }

export type HomeRows = {
  /** The ListenBrainz username; "" until one is set in Settings. */
  username: string
  /** A check of ListenBrainz is queued or running. */
  checking: boolean
  /** Why the last check failed; null once one succeeds. */
  notice: string | null
  /** The shown series, in row order (hidden ones left out). */
  rows: SeriesRow[]
  /** Every series in row order, hidden ones too: what Edit rows lists. */
  layout: RowSetting[]
}

/** One series as Edit rows lists it. */
export type RowSetting = {
  series: string
  name: string
  hidden: boolean
}

/** One track of a Playlist, as ListenBrainz listed it. */
export type PlaylistTrack = {
  id: number
  position: number
  title: string
  artist: string
  album: string | null
  /** Seconds. */
  duration: number | null
  recording_mbid: string | null
  /** Its Cover Art Archive thumbnail; null: none. */
  cover: string | null
  /** The Library track it is; null: not in the Library. */
  library_track_id: number | null
  /** That Library file's format ("flac", "aiff"); null: not in the Library. */
  library_format: string | null
  /** Its latest Download request (the same track's, from any Playlist); null: none to show. */
  request: DownloadState | null
}

/** A Playlist's own page: its card, its series' name and its tracks in order. */
export type PlaylistPage = PlaylistCard & {
  name: string
  /** Something fulfils Download requests: tracks can be picked to download. */
  downloads_available: boolean
  tracks: PlaylistTrack[]
}

export const USERNAME_SETTING = 'discovery.listenbrainz_username'

export function getRows(): Promise<HomeRows> {
  return apiGet<HomeRows>('/discovery/rows')
}

/** Save the row order and hidden set; showing a hidden series starts a check. Returns the home. */
export function editRows(layout: RowSetting[]): Promise<HomeRows> {
  return apiPut<HomeRows>('/discovery/rows', {
    order: layout.map((row) => row.series),
    hidden: layout.filter((row) => row.hidden).map((row) => row.series),
  })
}

/** Check ListenBrainz for new Playlists now (a no-op while a check runs). */
export function refresh(): Promise<{ job_id: string; started: boolean }> {
  return apiPost('/discovery/refresh')
}

/** An In Library Playlist track's Library file, streamed for the preview player. */
export function trackAudioUrl(trackId: number): string {
  return `/api/discovery/tracks/${trackId}/audio`
}

/** Deezer's 30-second clip of a Playlist track, looked up now (its URL expires). Rejects with
 * an `ApiError` of status 404 when Deezer has none that fits. */
export async function findPreview(trackId: number): Promise<string> {
  return (await apiGet<{ url: string }>(`/discovery/tracks/${trackId}/preview`)).url
}

/** Deezer's 30-second clip, looked up now: by Playlist track, or by Deezer track id (a Search
 * row). Rejects with an `ApiError` of status 404 when there's none. */
export async function findClip(clip: DeezerClip): Promise<string> {
  if (clip.kind === 'playlist-track') return findPreview(clip.id)
  return (await apiGet<{ url: string }>(`/discovery/deezer/tracks/${clip.id}/preview`)).url
}

/** One track Search found on Deezer. The `library_*` and `request` fields mean what they do on a
 * Playlist track (In Library here is by artist + title only). */
export type SearchTrack = {
  deezer_id: number
  title: string
  artist: { id: number | null; name: string }
  album: { id: number | null; title: string | null; cover: string | null }
  /** Seconds. */
  duration: number | null
  /** Normalised artist + title: rows with the same one are the same song. */
  match_key: string
  library_track_id: number | null
  library_format: string | null
  request: DownloadState | null
}

/** One album Search found on Deezer, as a card. `in_library`: the Library has an album of the
 * same album artist + title. */
export type SearchAlbum = {
  deezer_id: number
  title: string
  artist: { id: number | null; name: string }
  cover: string | null
  /** Deezer's `album`, `ep`, `single` or `compile`. */
  record_type: string | null
  in_library: boolean
}

/** One artist Search found on Deezer, as a round picture. `in_library`: the Library has that name
 * as an album artist. */
export type SearchArtist = {
  deezer_id: number
  name: string
  picture: string | null
  in_library: boolean
}

/** A Search artist page: the artist, Deezer's top 10 as track rows, and the discography newest
 * first (no compilations), each release with its year. */
export type SearchArtistPage = SearchArtist & {
  downloads_available: boolean
  top: SearchTrack[]
  releases: (SearchAlbum & { year: number | null })[]
}

/** A Deezer artist's page (through Bears). Rejects with an `ApiError` of status 502 when Deezer
 * can't be reached (or doesn't know the artist). */
export function getSearchArtist(deezerId: number): Promise<SearchArtistPage> {
  return apiGet<SearchArtistPage>(`/discovery/artists/${deezerId}`)
}

export type SearchResults = {
  query: string
  /** Something fulfils Download requests: tracks can be picked to download. */
  downloads_available: boolean
  artists: SearchArtist[]
  albums: SearchAlbum[]
  tracks: SearchTrack[]
}

/** A Search album page: the album, and its tracks in album order (a multi-disc album is one list). */
export type SearchAlbumPage = {
  deezer_id: number
  title: string
  artist: { id: number | null; name: string }
  cover: string | null
  record_type: string | null
  year: number | null
  downloads_available: boolean
  tracks: SearchTrack[]
}

/** A Deezer album's page (through Bears). Rejects with an `ApiError` of status 502 when Deezer
 * can't be reached (or doesn't know the album). */
export function getSearchAlbum(deezerId: number): Promise<SearchAlbumPage> {
  return apiGet<SearchAlbumPage>(`/discovery/albums/${deezerId}`)
}

/** Search Deezer (through Bears). Rejects with an `ApiError` of status 502 when Deezer can't be
 * reached. */
export function searchDeezer(query: string): Promise<SearchResults> {
  return apiGet<SearchResults>(`/discovery/search?${new URLSearchParams({ q: query }).toString()}`)
}

/** Download the picked Search tracks, by Deezer id: the server reads each from Deezer and makes
 * one Download request per song (one on its way is kept). `album` (the album page's title)
 * replaces each track's own Deezer album in the request. Resolves to those tracks as rows, with
 * their request; rejects with an `ApiError` (409 In Library / no downloader, 502 no Deezer). */
export async function downloadSearchTracks(deezerIds: number[], album?: string): Promise<SearchTrack[]> {
  const body = album === undefined ? { deezer_ids: deezerIds } : { deezer_ids: deezerIds, album }
  return (await apiPost<{ tracks: SearchTrack[] }>('/discovery/search/downloads', body)).tracks
}

/** A Library track's file, streamed for the preview player (an In Library Search row). */
export function libraryAudioUrl(libraryTrackId: number): string {
  return `/api/discovery/library/${libraryTrackId}/audio`
}

export function getPlaylist(id: number): Promise<PlaylistPage> {
  return apiGet<PlaylistPage>(`/discovery/playlists/${id}`)
}

/** Download the picked tracks of a Playlist: one request each. Returns the page again. */
export function downloadTracks(playlistId: number, trackIds: number[]): Promise<PlaylistPage> {
  return apiPost<PlaylistPage>(`/discovery/playlists/${playlistId}/downloads`, { track_ids: trackIds })
}

/** Delete a Playlist for good: a later check doesn't bring it back. */
export function deletePlaylist(id: number): Promise<void> {
  return apiDelete(`/discovery/playlists/${id}`)
}

/** A row's "Delete opened": delete that series' opened Playlists for good. Returns the home. */
export function deleteOpened(series: string): Promise<HomeRows> {
  return apiDelete<HomeRows>(`/discovery/rows/${series}/opened`)
}

/** The Playlist page was opened: its "New" mark clears for good. */
export function markOpened(id: number): Promise<void> {
  return apiPost(`/discovery/playlists/${id}/opened`)
}
