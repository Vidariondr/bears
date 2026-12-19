import { apiGet, apiPost, apiPut, apiPutForm } from '../../shared/api'
import type { CoverSearchAnswer, LinkPick } from '../../shared/covers'

export type LibraryAlbum = {
  id: number
  album: string | null
  album_artist: string | null
  /** The artists Navidrome makes of the album artist ("A feat. B" → A, B): each one filters. */
  album_artist_names: string[]
  year: number | null
  track_count: number
  scattered: boolean
}

export type AlbumFilter = 'scattered'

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
  /** The first track's folder has a Folder cover, which Navidrome shows before Embedded ones. */
  has_folder_cover: boolean
  tracks: LibraryTrack[]
}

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

/** `version` changes after a Change cover, so the browser fetches the new image. */
export function albumCoverUrl(id: number, version = 0): string {
  return `/api/library/albums/${id}/cover${version ? `?v=${version}` : ''}`
}

/** A finished Library edit: `edit_id` is its history entry, which `undoEdit` undoes. */
export type EditDone = { edit_id: number }

/** Album covers from iTunes, Deezer and the Cover Art Archive. */
export function searchCovers(query: string): Promise<CoverSearchAnswer> {
  return apiGet(`/library/cover-search?q=${encodeURIComponent(query)}`)
}

/** Make the image at a link the album's cover, following the Cover art mode. The server
 * downloads and checks it; a bad image is a 422 whose detail is meant for the user. */
export function changeAlbumCover(id: number, pick: LinkPick): Promise<EditDone> {
  return apiPut<EditDone>(`/library/albums/${id}/cover`, { url: pick.url, source: pick.source })
}

/** Make an uploaded image the album's cover (JPEG or PNG within the size cap, else a 422). */
export function uploadAlbumCover(id: number, file: File): Promise<EditDone> {
  const form = new FormData()
  form.append('file', file)
  return apiPutForm<EditDone>(`/library/albums/${id}/cover/upload`, form)
}

/** Undo an edit; a 409 whose detail says why it can't be (e.g. changed outside Bears since). */
export function undoEdit(editId: number): Promise<EditDone> {
  return apiPost<EditDone>(`/library/edits/${editId}/undo`, {})
}

export function getScan(): Promise<ScanState> {
  return apiGet<ScanState>('/library/scan')
}

export function startScan(full: boolean): Promise<{ job_id: string; started: boolean }> {
  return apiPost('/library/scan', { full })
}
