import { apiDelete, apiGet, apiPatch, apiPost, apiPut, apiPutForm } from '../../shared/api'
import type { CoverSearchAnswer, LinkPick } from '../../shared/covers'
import type { DownloadState } from '../../shared/downloadState'

export type LibraryAlbum = {
  id: number
  album: string | null
  /** The release comment ("Streaming release") shown after the name; null when it has none. */
  album_comment: string | null
  album_artist: string | null
  /** The artists Navidrome makes of the album artist ("A feat. B" → A, B): each one filters. */
  album_artist_names: string[]
  year: number | null
  track_count: number
  scattered: boolean
  /** A track of it waits on a Pending move. */
  pending_move: boolean
  /** The linked Release's source; null: no Release linked. */
  release_source: ReleaseSource | null
  /** Against the cached tracklist; both null while none is cached (show the plain count). */
  release_track_count: number | null
  missing_count: number | null
  /** What Link all albums proposes for it; null when linked or nothing is proposed. */
  proposal: Proposal | null
}

/** A Proposed Release: "confident" (one Release to confirm) or "ambiguous" (choose by hand). */
export type Proposal = {
  kind: 'confident' | 'ambiguous'
  source: ReleaseSource | null
  release_id: string | null
  url: string | null
  title: string | null
  date: string | null
  /** The Release stands for this many identical editions. */
  editions: number | null
  /** The Missing tracks linking it would add. */
  missing_count: number | null
}

export type ReleaseSource = 'musicbrainz' | 'deezer'

export type AlbumFilter = 'missing' | 'scattered' | 'unlinked' | 'pending_move' | 'proposed'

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
  /** Waiting for Navidrome to rescan before it moves. */
  pending_move: boolean
  /** Its Redownload, while requested, waiting in import or failed. */
  download: DownloadState | null
}

/** What the floating preview player needs of a track. */
export type PlayableTrack = Pick<LibraryTrack, 'id' | 'format' | 'title' | 'artist'>

export type AlbumDetail = LibraryAlbum & {
  /** Relative to the music folder; null when the album isn't Scattered. */
  scattered_folders: string[] | null
  /** The first track's folder has a Folder cover, which Navidrome shows before Embedded ones. */
  has_folder_cover: boolean
  release: ReleaseLink | null
  tracks: LibraryTrack[]
  /** What the album offers; empty while nothing fulfils downloads (the downloader is off). */
  actions: AlbumAction[]
}

/** 'find_download': Find download, Find all missing and their Retry; 'redownload': Retry of a
 * track's failed Redownload. */
export type AlbumAction = 'find_download' | 'redownload'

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
  release_track_id: string | null
  /** A Missing track's Download request, while requested, waiting in import or failed. */
  download: DownloadState | null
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
  /** Getting tracklists (after a scan): albums done / total while it is queued or running. */
  tracklists: { done: number; total: number | null; text: string } | null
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

/** The rows of these albums, as the list shows them (an album gone since is left out). */
export function albumRows(ids: number[]): Promise<LibraryAlbum[]> {
  const params = new URLSearchParams()
  for (const id of ids) params.append('id', String(id))
  return apiGet<LibraryAlbum[]>(`/library/albums/rows?${params}`)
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

/** `version` changes after a Change cover, so the browser fetches the new image. */
export function albumCoverUrl(id: number, version = 0): string {
  return `/api/library/albums/${id}/cover${version ? `?v=${version}` : ''}`
}

/** A finished Library edit: `entry_id` is its history entry, which `undoEdit` undoes. */
export type EditDone = { entry_id: number }

/** Album covers from iTunes, Deezer, the Cover Art Archive and Discogs (with a token). */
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

// --- The track modal and Recent edits ---------------------------------------------------------

/** Every tag Bears writes, by its core.tags name; Separate artists are lists. */
export type TrackTags = {
  title: string | null
  artist: string | null
  artists: string[] | null
  album: string | null
  album_artist: string | null
  album_artists: string[] | null
  track: number | null
  disc: number | null
  year: number | null
  genre: string[] | null
  musicbrainz_trackid: string | null
  musicbrainz_releasetrackid: string | null
  musicbrainz_albumid: string | null
  /** Read-only. */
  isrc: string | null
}

export type EditableTag = Exclude<keyof TrackTags, 'isrc'>

/** The fields to change; a blank one (null, []) is removed from the file. */
export type TagChanges = Partial<Pick<TrackTags, EditableTag>>

export type TrackDetail = {
  id: number
  tags: TrackTags
  /** Relative to the music folder. */
  path: string
  format: string
  /** Bits per second. */
  bitrate: number | null
  length: number | null
  /** Where a Pending move takes the file (relative); null when none waits. */
  pending_move: string | null
  /** 'redownload' while something fulfils downloads. */
  actions: 'redownload'[]
}

export type EditPreview = {
  verdict: 'unchanged' | 'changes' | 'unknown'
  /** Plain words: what the edit does to Navidrome's favorites and stars. */
  messages: string[]
  /** Plain words: why saving would be refused. */
  blocked: string[]
  /** Hand back when saving, unless the verdict is "unchanged". */
  confirm: string | null
  /** Where the file goes (relative); null when it stays put. */
  moves_to: string | null
  /** The move waits for Navidrome to rescan (a Pending move). */
  move_waits: boolean
}

export type EditFile = {
  track_id: number
  /** Where the edit left the file, relative. */
  path: string
  move_to: string | null
  outcome: 'done' | 'pending_move' | 'not_moved'
  /** e.g. "not moved: changed outside Bears". */
  note: string | null
}

/** The Undo of a Recent edit, folded into that edit's line: its own files' outcomes. */
export type EditUndo = {
  id: number
  created_at: string
  waiting_for_navidrome: boolean
  files: EditFile[]
}

export type EditEntry = {
  id: number
  label: string
  created_at: string
  undone: boolean
  /** Set on an Undo listed alone (the edit it undid is past the list). */
  undo_of: number | null
  waiting_for_navidrome: boolean
  files: EditFile[]
  /** The Undo of this edit, which isn't listed again. */
  undo: EditUndo | null
}

export function getTrack(id: number): Promise<TrackDetail> {
  return apiGet<TrackDetail>(`/library/tracks/${id}`)
}

export function previewTrackEdit(id: number, tags: TagChanges): Promise<EditPreview> {
  return apiPatch<EditPreview>(`/library/tracks/${id}`, { tags, dry_run: true })
}

/** Saves; a 409 (code `confirmation_needed` or `edit_refused`) says why it didn't. */
export function saveTrackEdit(id: number, tags: TagChanges, confirm: string | null): Promise<TrackDetail> {
  return apiPatch<TrackDetail>(`/library/tracks/${id}`, { tags, confirm })
}

export function listEdits(): Promise<EditEntry[]> {
  return apiGet<EditEntry[]>('/library/edits')
}

export function previewUndo(id: number): Promise<EditPreview> {
  return apiPost<EditPreview>(`/library/edits/${id}/undo`, { dry_run: true })
}

/** A Move to album preview: an edit preview plus plain-words warnings (a number already taken). */
export type AlbumMovePreview = EditPreview & { warnings: string[] }

export function previewMoveToAlbum(trackId: number, albumId: number): Promise<AlbumMovePreview> {
  return apiPost<AlbumMovePreview>(`/library/tracks/${trackId}/move-to-album`, { album_id: albumId, dry_run: true })
}

/** Moves; a 409 (code `confirmation_needed` or `edit_refused`) says why it didn't. */
export function moveToAlbum(trackId: number, albumId: number, confirm: string | null): Promise<TrackDetail> {
  return apiPost<TrackDetail>(`/library/tracks/${trackId}/move-to-album`, { album_id: albumId, confirm })
}

/** A folder in the music folder with no audio under it, only files left behind. */
export type LeftoverFolder = {
  /** Relative to the music folder. */
  path: string
  /** Names relative to the folder ("Disc 2/cover.jpg"), sizes in bytes. */
  files: { name: string; size: number }[]
  /** Sub-folders with nothing in them, relative to the folder. */
  empty_folders: string[]
}

/** The Leftover folders, leaving out the Dismissed folders (and everything under them), which come
 * as `dismissed`: only the ones still there. */
export function listLeftoverFolders(): Promise<{ folders: LeftoverFolder[]; dismissed: { path: string }[] }> {
  return apiGet('/library/leftover-folders')
}

/** Dismissed folders leave the list and are never deleted, until brought back. Not a Library edit;
 * a 409 says which folder is no longer there (nothing is dismissed then). */
export function dismissLeftoverFolders(paths: string[]): Promise<void> {
  return apiPost('/library/leftover-folders/dismiss', { paths })
}

export function bringBackLeftoverFolder(path: string): Promise<void> {
  return apiPost('/library/leftover-folders/bring-back', { path })
}

/** Deletes them as one Library edit (Undo in Recent edits puts them back); a 409 says which
 * folder is gone or has gained audio since it was listed (nothing is deleted then). */
export function deleteLeftoverFolders(paths: string[]): Promise<{ entry_id: number; deleted: number }> {
  return apiPost('/library/leftover-folders/delete', { paths })
}

/** Undoes an edit; a 409 (code `confirmation_needed` or `edit_refused`) says why it didn't. */
export function undoEdit(id: number, confirm: string | null = null): Promise<{ entry_id: number }> {
  return apiPost(`/library/edits/${id}/undo`, { confirm })
}

export type LinkAllState = {
  running: boolean
  /** Albums done / total. */
  progress: { done: number; total: number | null; text: string } | null
  /** Albums with a Proposed Release waiting for review. */
  proposed: number
  /** Albums tried without a confident result: "Retry skipped" tries them again. */
  skipped: number
}

export function getLinkAll(): Promise<LinkAllState> {
  return apiGet<LinkAllState>('/library/link-all')
}

export function startLinkAll(retrySkipped: boolean): Promise<{ job_id: string; started: boolean }> {
  return apiPost('/library/link-all', { retry_skipped: retrySkipped })
}

export function cancelLinkAll(): Promise<void> {
  return apiPost('/library/link-all/cancel')
}

export type AlbumProposal = {
  proposal: Proposal
  /** A confident one's Release next to the album's tracks. */
  preview: ReleasePreview | null
  /** An ambiguous one's search results, best fit first. */
  results: ReleaseResult[]
}

export function getAlbumProposal(id: number): Promise<AlbumProposal> {
  return apiGet<AlbumProposal>(`/library/albums/${id}/proposal`)
}

export type ProposalLinked = Pick<LibraryAlbum, 'release_track_count' | 'missing_count'> & {
  album_id: number
  release_source: ReleaseSource
}

/** "Link checked": each album linked to its confident Proposed Release. */
export function linkProposals(albumIds: number[]): Promise<{ linked: ProposalLinked[] }> {
  return apiPost('/library/proposals/link', { album_ids: albumIds })
}

// --- Download requests --------------------------------------------------------------------------

export type DownloadRequest = { id: number; status: DownloadState['status'] }

/** Redownload the track (or get the request already on its way). */
export function redownloadTrack(id: number): Promise<DownloadRequest> {
  return apiPost<DownloadRequest>(`/library/tracks/${id}/redownload`)
}

/** Find download for these Missing tracks of the album; none named: every Missing track. */
export function findDownload(albumId: number, releaseTrackIds?: string[]): Promise<DownloadRequest[]> {
  return apiPost<DownloadRequest[]>(`/library/albums/${albumId}/missing/download`, {
    release_track_ids: releaseTrackIds ?? null,
  })
}

// --- Edit album -------------------------------------------------------------------------------

export type AlbumTag = 'album' | 'album_artist' | 'album_artists' | 'year'

/** One album-level field as the album's tracks have it; `mixed`: they differ. */
export type AlbumField = { value: string | number | string[] | null; mixed: boolean }

export type AlbumFields = Record<AlbumTag, AlbumField>

export type AlbumTagChanges = Partial<Pick<TrackTags, AlbumTag>>

export type AlbumEditPreview = EditPreview & {
  /** How many of the album's files move. */
  moving: number
}

export type AlbumEdited = {
  entry_id: number
  /** The album's id now: renaming an album gives it a new one. */
  album_id: number | null
}

export async function getAlbumFields(albumId: number): Promise<AlbumFields> {
  return (await apiGet<{ fields: AlbumFields }>(`/library/albums/${albumId}/tags`)).fields
}

export function previewAlbumEdit(albumId: number, tags: AlbumTagChanges): Promise<AlbumEditPreview> {
  return apiPatch<AlbumEditPreview>(`/library/albums/${albumId}`, { tags, dry_run: true })
}

/** Saves on every track or none; a 409 (code `confirmation_needed` or `edit_refused`) says why
 * it didn't. */
export function saveAlbumEdit(albumId: number, tags: AlbumTagChanges, confirm: string | null): Promise<AlbumEdited> {
  return apiPatch<AlbumEdited>(`/library/albums/${albumId}`, { tags, confirm })
}

// --- Rename artist ---------------------------------------------------------------------------

export type RenameArtistPreview = {
  /** Every changed string, old → new, by album. */
  albums: {
    album_id: number | null
    album: string | null
    album_artist: string | null
    /** The album's release comment, shown after its name. */
    album_comment: string | null
    changes: { old: string; new: string }[]
  }[]
  /** The new name is already in the library: the two merge. */
  merges_with: { name: string; albums: number } | null
  new_album_ids: number
  moving: number
  move_waits: boolean
  /** The prompt: the artist's star is lost, albums get new ids, tracks move. */
  messages: string[]
  /** Why Rename is disabled (a Pending move, clashes). */
  blocked: string[]
  clashes: { from: string; to: string }[]
  confirm: string | null
}

/** `also`: other names renamed onto `newName` in the same edit (Spelled two ways). */
export function previewRenameArtist(name: string, newName: string, also: string[] = []): Promise<RenameArtistPreview> {
  return apiPost<RenameArtistPreview>('/library/artists/rename', { name, also, new_name: newName, dry_run: true })
}

/** Renames on every track or none: one Undo entry. */
export function renameArtist(
  name: string,
  newName: string,
  confirm: string | null,
  also: string[] = [],
): Promise<{ entry_id: number }> {
  return apiPost<{ entry_id: number }>('/library/artists/rename', { name, also, new_name: newName, confirm })
}

// --- Spelled two ways ------------------------------------------------------------------------

export type Spelling = { name: string; tracks: number }

/** One artist Spelled two ways: its spellings, most tracks first (ASCII first on a tie). */
export type SpellingGroup = { spellings: Spelling[] }

export type SpellingGroups = {
  groups: SpellingGroup[]
  /** Not the same artist: hidden until another spelling joins. */
  hidden: SpellingGroup[]
}

export function listSpellings(): Promise<SpellingGroups> {
  return apiGet<SpellingGroups>('/library/spellings')
}

/** Not the same artist: hides the group of exactly these spellings. */
export function dismissSpellings(spellings: string[]): Promise<void> {
  return apiPost('/library/spellings/dismiss', { spellings })
}

/** Flag again: shows a hidden group again. */
export function flagSpellings(spellings: string[]): Promise<void> {
  return apiPost('/library/spellings/flag', { spellings })
}

// --- Write Release to files -------------------------------------------------------------------

export type WriteReleasePreview = AlbumEditPreview & {
  /** Tracks that get their release track id too. */
  matched: number
  /** Tracks not on the Release: they get only the album id. */
  unmatched: number
  /** Plain words: which tracks get which id. */
  notes: string[]
}

export function previewWriteRelease(albumId: number): Promise<WriteReleasePreview> {
  return apiPost<WriteReleasePreview>(`/library/albums/${albumId}/write-release`, { dry_run: true })
}

/** Writes on every track or none; a 409 (code `confirmation_needed` or `edit_refused`) says why
 * it didn't. */
export function writeRelease(albumId: number, confirm: string | null): Promise<AlbumEdited> {
  return apiPost<AlbumEdited>(`/library/albums/${albumId}/write-release`, { confirm })
}
