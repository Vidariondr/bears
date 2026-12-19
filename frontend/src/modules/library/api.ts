import { apiDelete, apiGet, apiPost, apiPut } from '../../shared/api'

export type LibraryAlbum = {
  id: number
  album: string | null
  album_artist: string | null
  /** The artists Navidrome makes of the album artist ("A feat. B" → A, B): each one filters. */
  album_artist_names: string[]
  year: number | null
  track_count: number
  scattered: boolean
  /** The linked Release's source; null: no Release linked. */
  release_source: ReleaseSource | null
  /** Against the cached tracklist; both null while none is cached (show the plain count). */
  release_track_count: number | null
  missing_count: number | null
}

export type ReleaseSource = 'musicbrainz' | 'deezer'

export type AlbumFilter = 'missing' | 'scattered' | 'unlinked'

export type ArtistStrip = { name: string; albums: number; tracks: number }

export type AlbumPage = {
  albums: LibraryAlbum[]
  /** Pass back as `cursor` for the next page; null on the last one. */
  next_cursor: string | null
  total: number
  /** Per filter chip: the albums the chip would show with the current search and artist. */
  counts: Record<AlbumFilter, number>
  artist: ArtistStrip | null
  music_folder: string
}

export type LibraryTrack = {
  id: number
  disc: number | null
  track: number | null
  title: string | null
  artist: string | null
  artist_names: string[]
  length: number | null
  format: string
  /** Relative to the music folder. */
  folder: string
}

export type AlbumDetail = LibraryAlbum & {
  /** Relative to the music folder; null when the album isn't Scattered. */
  scattered_folders: string[] | null
  release: ReleaseLink | null
  tracks: LibraryTrack[]
}

export type ReleaseLink = {
  source: ReleaseSource
  release_id: string
  /** 'tags': named by the files' tags; 'hand': picked in Bears. */
  origin: 'tags' | 'hand'
}

export type ReleaseTrack = {
  disc: number
  position: number
  title: string | null
  artist: string | null
  length: number | null
  /** The album's track that is this one; null: a Missing track. */
  track_id: number | null
}

/** A Release's tracklist paired with the album's tracks. */
export type ReleasePreview = {
  source: ReleaseSource
  release_id: string
  /** The Release's page at its source. */
  url: string
  title: string | null
  date: string | null
  status: string | null
  type: string | null
  tracks: ReleaseTrack[]
  matched: number
  total: number
  /** The album's tracks that aren't on the Release. */
  unmatched_track_ids: number[]
}

export type AlbumRelease = ReleasePreview & { origin: ReleaseLink['origin'] }

/** One Find Release search result. */
export type ReleaseResult = {
  source: ReleaseSource
  release_id: string
  url: string
  title: string | null
  artist: string | null
  date: string | null
  /** MusicBrainz only. */
  country: string | null
  /** MusicBrainz only: "CD", "2×CD", "CD + DVD". */
  format: string | null
  track_count: number | null
  /** MusicBrainz only: "Official", "Bootleg", … */
  status: string | null
  type: string | null
}

export type ReleaseSearch = {
  /** The query used. */
  artist: string
  album: string
  /** Best fit first. */
  results: ReleaseResult[]
  /** A sentence per source that couldn't be searched. */
  failed: string[]
}

/** A search result, or a pasted release link or id. */
export type ReleaseRef = { source: ReleaseSource; release_id: string } | { ref: string }

export type ScanState = {
  running: boolean
  progress: { done: number; total: number | null; text: string } | null
  started_at: string | null
  finished_at: string | null
  added: number
  removed: number
  changed: number
  unreadable: number
  unreadable_paths: string[]
  first_scan_done: boolean
}

export type AlbumQuery = { q: string; artist: string | null; filters: AlbumFilter[] }

export const PAGE_SIZE = 100

export function listAlbums(query: AlbumQuery, cursor: string | null = null): Promise<AlbumPage> {
  const params = new URLSearchParams({ q: query.q, limit: String(PAGE_SIZE) })
  if (query.artist) params.set('artist', query.artist)
  for (const filter of query.filters) params.append('filter', filter)
  if (cursor) params.set('cursor', cursor)
  return apiGet<AlbumPage>(`/library/albums?${params}`)
}

export function getAlbum(id: number): Promise<AlbumDetail> {
  return apiGet<AlbumDetail>(`/library/albums/${id}`)
}

/** The album's Release and tracklist: fetched from the source the first time, then cached. */
export function getAlbumRelease(id: number): Promise<AlbumRelease> {
  return apiGet<AlbumRelease>(`/library/albums/${id}/release`)
}

export function refreshAlbumRelease(id: number): Promise<AlbumRelease> {
  return apiPost<AlbumRelease>(`/library/albums/${id}/release/refresh`, {})
}

/** Find Release: MusicBrainz and Deezer searched for album artist + album, best fit first. */
export function searchReleases(id: number, query: { artist?: string; album?: string }): Promise<ReleaseSearch> {
  return apiPost<ReleaseSearch>(`/library/albums/${id}/release-search`, query)
}

/** A Release's tracklist next to the album's tracks, before linking it. */
export function previewRelease(id: number, ref: ReleaseRef): Promise<ReleasePreview> {
  return apiPost<ReleasePreview>(`/library/albums/${id}/release-preview`, ref)
}

/** Link the album by hand (Bears' database only, no file is written). */
export function linkRelease(id: number, source: ReleaseSource, releaseId: string): Promise<AlbumRelease> {
  return apiPut<AlbumRelease>(`/library/albums/${id}/release`, { source, release_id: releaseId })
}

export function unlinkRelease(id: number): Promise<void> {
  return apiDelete<void>(`/library/albums/${id}/release`)
}

export function albumCoverUrl(id: number): string {
  return `/api/library/albums/${id}/cover`
}

/** Streams the track's file for the preview player. */
export function trackAudioUrl(id: number): string {
  return `/api/library/tracks/${id}/audio`
}

export function getScan(): Promise<ScanState> {
  return apiGet<ScanState>('/library/scan')
}

export function startScan(full: boolean): Promise<{ job_id: string; started: boolean }> {
  return apiPost('/library/scan', { full })
}

/** One file moving in a Gather; paths are relative to the music folder. */
export type GatherMove = { from: string; to: string; clash: boolean }

export type LeftBehind = {
  folder: string
  /** Names of what stays in the folder; a sub-folder ends in "/". */
  files: string[]
}

export type GatherPreview = {
  /** The folder the album ends up in (the parent of its disc folders); null when blocked early. */
  into: string | null
  folder_count: number
  tracks: (GatherMove & { track_id: number; title: string | null })[]
  /** Sidecars (`Title.lrc`) and a Folder cover moving along. */
  files: GatherMove[]
  left_behind: LeftBehind[]
  /** Why Gather is disabled, in plain words; empty when it can run. */
  blocked: string[]
}

export type GatherResult = {
  entry_id: number
  moved: number
  removed_folders: string[]
  left_behind: LeftBehind[]
}

export function previewGather(albumId: number): Promise<GatherPreview> {
  return apiGet<GatherPreview>(`/library/albums/${albumId}/gather`)
}

export function runGather(albumId: number): Promise<GatherResult> {
  return apiPost<GatherResult>(`/library/albums/${albumId}/gather`)
}

export function undoEdit(entryId: number): Promise<{ entry_id: number }> {
  return apiPost(`/library/edits/${entryId}/undo`, {})
}
