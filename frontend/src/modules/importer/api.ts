import { type AcoustidStatus, ApiError, apiDelete, apiGet, apiPost, apiPut, apiPutForm } from '../../shared/api'
import type { CoverSearchAnswer, LinkPick } from '../../shared/covers'

export type TrackCandidate = {
  /** Opaque and stable for the Incoming track's life: requests name a Candidate by it. */
  id: string
  source: string
  confidence: number
  title?: string | null
  artist?: string | null
  album?: string | null
  album_artist?: string | null
  track?: number | null
  disc?: number | null
  year?: number | null
  musicbrainz_trackid?: string | null
  musicbrainz_releasetrackid?: string | null
  musicbrainz_albumid?: string | null
  /** Separate artists (GLOSSARY.md) for `artist` / `album_artist`; empty when the source doesn't
   * name them one by one, and then Accept writes no list. */
  artists?: string[]
  album_artists?: string[]
  cover_url?: string | null
  /** The Release's type when it isn't a plain Album ("Single", "Compilation", "EP · Live"); for
   * display only, never a tag. */
  release_type?: string | null
  /** The Release's disambiguation comment ("Streaming release"), written as a tag. */
  album_comment?: string | null
  /** The recording's ISRC, for matching only (never written). */
  isrc?: string | null
  /** Set on a Library Candidate only (source "library"). */
  library_fit?: LibraryFit | null
  /** Set on a Replacement Candidate only (source "replacement"): a Redownload's file. */
  replacement?: Replacement | null
  fits_existing_album: boolean
  existing_album_track_count?: number | null
  existing_album_tracks?: ExistingAlbumTrack[] | null
  /** The Existing album's release comment, shown after its name; null when it has none. */
  existing_album_comment?: string | null
  track_number_taken?: boolean
  /** Joining a Library album whose disc no Release track gave, `disc` is the one it takes there
   * (Move to album's rule); `disc_cleared` when that is none, so Accept removes the file's own;
   * `disc_warning` when it will stand apart as "Disc 0". */
  disc_cleared?: boolean
  disc_warning?: string | null
  /** File name of the Existing album's Folder cover (served at `folderCoverUrl`); null for a new
   * album or one without a cover file. */
  folder_cover?: string | null
}

/** What a Library Candidate does to its album: fills one of its Missing tracks, duplicates a track
 * the album already has (Accept still allowed), or (`joins`) joins an album by the same album
 * artist and name but another edition or Release. `probable` when only the title and length
 * matched. `disc` / `track` are the Release's position; `discs` its disc count (none for `joins`). */
export type LibraryFit = {
  kind: 'fills' | 'duplicate' | 'joins'
  probable: boolean
  album?: string | null
  disc?: number | null
  track?: number | null
  discs?: number | null
  /** `joins` only: the album name the track came with ("Doolittle (Remastered)"). */
  track_album?: string | null
  /** Pinned: the file was downloaded to fill this Missing track (a Download request). */
  requested?: boolean
  /** Requested only: the file's length is over 3 s off the tracklist's (likely another version). */
  length_differs?: boolean
}

/** A file's format (extension), bitrate (bits per second) and length (seconds). */
export type AudioFacts = { format: string; bitrate: number | null; length: number | null }

/** What a Replacement Candidate replaces: the Library track a Redownload was asked for, its audio
 * against the new file's, and `waiting` (plain words) while Accept must wait for a Pending move. */
export type Replacement = {
  track_id: number
  album: string | null
  disc: number | null
  track: number | null
  old: AudioFacts
  new: AudioFacts
  length_differs: boolean
  waiting: string | null
}

export type ExistingAlbumTrack = {
  disc?: number | null
  track?: number | null
  title: string
  filename: string
}

export type PendingImport = {
  id: string
  source_path: string
  status: string
  candidates: TrackCandidate[]
  chosen_candidate_id: string | null
  error: string | null
  matching_step: string | null
  existing_tags: Record<string, string | number | string[]>
  /** How long the file plays, in seconds; only read while awaiting review. */
  length?: number | null
  /** Whether the file has an Embedded cover (served at `pendingCoverUrl`); only checked while it
   * awaits review. */
  has_embedded_cover: boolean
  /** Whether that Embedded cover really is a JPEG or PNG, so file mode can move it into the album
   * folder; otherwise Accept keeps it in the file. */
  embedded_cover_is_jpeg_or_png: boolean
  /** Whether the file holds any picture at all (a back cover or booklet scan counts): what file
   * mode clears. Only checked while it awaits review. */
  has_embedded_pictures: boolean
  /** The cover the user picked for Accept to use (served at `chosenCoverUrl`); `source` is a
   * Candidate source, "embedded", "folder", "upload" or what a link pick named; `url` is the link it
   * was downloaded from (null for an embedded, folder or uploaded one). Null without one. */
  chosen_cover?: { source: string; url?: string | null } | null
  /** "This cover isn't square (1280 × 720)." when the Chosen cover, else the Embedded cover, isn't
   * square; null otherwise. Only checked while it awaits review. */
  cover_warning?: string | null
  /** Where Reject moved the file (the import folder's rejected area); null otherwise. */
  rejected_path: string | null
  /** The Incoming album it is a member of (`listIncomingAlbums`); null for a single Incoming track. */
  incoming_album_id?: string | null
  /** Its Download request already says where it goes (a Replacement or pinned Library Candidate):
   * it can't be grouped by hand. */
  requested?: boolean
  /** What the review page points out while it awaits review (e.g. it doesn't sound like the
   * recording picked in Discovery); served, never stored. */
  review_warnings?: string[]
  /** The final tags Accept wrote (Candidate field names); null unless accepted, or if not recorded. */
  final_tags: Record<string, string | number | string[]> | null
  /** The library path Accept moved the file to; null unless accepted, or if not recorded. */
  library_path: string | null
  /** When it was accepted/rejected; null while in flight or if not recorded. */
  handled_at: string | null
  /** Only on Accept's response: why the track went in without ReplayGain or the cover it should have had. */
  warning?: string | null
  created_at: string
  updated_at: string
}

export type ImporterStatus = {
  module: string
  status: string
  acoustid: AcoustidStatus
  /** Navidrome's split rules for a single artist string, as Bears mirrors them. */
  artist_split: string[]
}

export type TagsOverride = {
  title?: string | null
  artist?: string | null
  album?: string | null
  album_artist?: string | null
  track?: number | null
  disc?: number | null
  year?: number | null
  /** Empty: Accept writes no list. */
  artists?: string[]
  album_artists?: string[]
}

export function listPending(): Promise<PendingImport[]> {
  return apiGet<PendingImport[]>('/importer/pending')
}

/** An Incoming album: `folder` relative to the import folder (null when grouped by hand),
 * `member_ids` its Incoming tracks still in flight, in path order. Only ones with 2 or more. */
export type IncomingAlbum = { id: string; folder: string | null; member_ids: string[] }

export function listIncomingAlbums(): Promise<IncomingAlbum[]> {
  return apiGet<IncomingAlbum[]>('/importer/albums')
}

/** Review as an album: two or more single Incoming tracks become an Incoming album grouped by hand. */
export function groupByHand(memberIds: string[]): Promise<IncomingAlbum> {
  return apiPost<IncomingAlbum>('/importer/albums', { member_ids: memberIds })
}

/** One Release an Incoming album could be (an album Candidate). `id` is `<source>:<release_id>`;
 * a Library one's release is the Library album's key. `held`: members on it, null while unknown. */
export type AlbumCandidate = {
  id: string
  source: 'musicbrainz' | 'deezer' | 'library'
  release_id: string
  origin: 'candidates' | 'search' | 'library' | 'manual'
  album: string | null
  album_artist: string | null
  album_artists: string[]
  date: string | null
  type: string | null
  country: string | null
  format: string | null
  track_count: number | null
  cover_url: string | null
  url: string | null
  held: number | null
}

/** One track of the chosen Release with the members on it (two or more: a clash). */
export type AlbumTrack = {
  disc: number
  position: number
  title: string | null
  artist: string | null
  artists: string[]
  length: number | null
  member_ids: string[]
}

/** Title, artist, album and track as the album panel compares them. */
export type ShownTags = { title: string | null; artist: string | null; album: string | null; track: number | null }

/** A member of an Incoming album: its file, and its tags in the file and as Accept album will
 * write them (`will_be`, null while it's on no track). */
export type AlbumMember = {
  id: string
  file_name: string
  /** Relative to the import folder. */
  path: string
  format: string
  length: number | null
  status: string
  error: string | null
  file_tags: ShownTags
  will_be: ShownTags | null
}

/** Accept album's progress: running, failed (the rest wait for Try again), or done. */
export type AlbumAccept = {
  status: 'running' | 'failed' | 'done'
  done: number
  total: number
  error: string | null
  warnings: string[]
}

/** The album panel (`getIncomingAlbum`). */
export type IncomingAlbumDetail = {
  id: string
  folder: string | null
  members: AlbumMember[]
  total: number
  matching: number
  album: string | null
  album_artist: string | null
  album_artists: string[]
  candidates: AlbumCandidate[]
  chosen_id: string | null
  /** Null when nothing is chosen or its tracks couldn't be fetched (`tracklist_error`). */
  tracks: AlbumTrack[] | null
  not_on_release: string[]
  tracklist_error: string | null
  search_failed: string[]
  /** What holds Accept album back; empty when it can go. */
  blockers: string[]
  accept: AlbumAccept | null
  /** Edit tags over the chosen Release (`tracks`, `album`, ... stay the Release's). */
  tag_edits: AlbumTagEdits
  /** Tag by hand's form; null while a Release is used. */
  tag_by_hand: HandTags | null
  /** The one cover Accept album gives every member. */
  cover?: AlbumCover | null
}

type Edited<T> = { [K in keyof T]?: T[K] | null }

/** Edit tags: only the edited fields. An edited artist without its own Separate artists has
 * none (Navidrome splits it); `tracks` is keyed by "<disc>-<position>". */
export type AlbumTagEdits = {
  album: Edited<{ album: string; album_artist: string; year: number; genre: string[]; album_artists: string[] }>
  tracks: Record<string, Edited<{ title: string; artist: string; artists: string[] }>>
}

/** One member's row of Tag by hand. */
export type HandRow = {
  member_id: string
  disc: number | null
  track: number | null
  title: string | null
  artist: string | null
  artists: string[]
}

/** Tag by hand: no Release, the album fields and a row per member. */
export type HandTags = {
  album: { album: string | null; album_artist: string | null; year: number | null; genre: string[] }
  rows: HandRow[]
}

/** The cover Accept album gives every member of an Incoming album. `source` says where it comes
 * from (the caption's tooltip only: a Chosen cover's source, "dropped", "embedded", "folder",
 * an album Candidate's source, or "none"); `actions` what Accept album does with it. The
 * `*_url`s are Change cover's tiles, null when there's none. */
export type AlbumCover = {
  url: string | null
  source: string
  actions: string[]
  chosen: { source: string; url?: string | null } | null
  dropped_url: string | null
  embedded_url: string | null
  folder_url: string | null
}

/** Which cover to make the Incoming album's Chosen cover. */
export type AlbumCoverPick =
  | { kind: 'dropped' }
  | { kind: 'embedded' }
  | { kind: 'folder' }
  | { kind: 'candidate'; candidate_id: string }
  | LinkPick

/** Change cover for an Incoming album: fetched and checked at once (a bad image is a 422). */
export function chooseAlbumCover(id: string, pick: AlbumCoverPick): Promise<IncomingAlbumDetail> {
  return apiPut<IncomingAlbumDetail>(`${albumPath(id)}/chosen-cover`, pick)
}

export function uploadAlbumCover(id: string, file: File): Promise<IncomingAlbumDetail> {
  const form = new FormData()
  form.append('file', file)
  return apiPutForm<IncomingAlbumDetail>(`${albumPath(id)}/chosen-cover/upload`, form)
}

/** "Use default" for an Incoming album's cover. */
export function clearAlbumCover(id: string): Promise<IncomingAlbumDetail> {
  return apiDelete<IncomingAlbumDetail>(`${albumPath(id)}/chosen-cover`)
}

export function getIncomingAlbum(id: string): Promise<IncomingAlbumDetail> {
  return apiGet<IncomingAlbumDetail>(`/importer/albums/${encodeURIComponent(id)}`)
}

export function chooseAlbumRelease(id: string, candidate: AlbumCandidate): Promise<IncomingAlbumDetail> {
  return apiPut<IncomingAlbumDetail>(`/importer/albums/${encodeURIComponent(id)}/release`, candidate)
}

export function searchAlbumReleases(
  id: string,
  query: string,
): Promise<{ results: AlbumCandidate[]; failed: string[] }> {
  return apiPost(`/importer/albums/${encodeURIComponent(id)}/release-search`, { query })
}

const albumPath = (id: string) => `/importer/albums/${encodeURIComponent(id)}`

/** Put a member on a Release track by hand ("<disc>-<position>"), or null: Not on this Release. */
export function placeAlbumMember(id: string, memberId: string, track: string | null): Promise<IncomingAlbumDetail> {
  return apiPut<IncomingAlbumDetail>(`${albumPath(id)}/placements/${encodeURIComponent(memberId)}`, { track })
}

export function takeOutOfAlbum(id: string, memberId: string): Promise<{ status: string }> {
  return apiPost(`${albumPath(id)}/members/${encodeURIComponent(memberId)}/take-out`)
}

export function breakUpAlbum(id: string): Promise<{ status: string }> {
  return apiPost(`${albumPath(id)}/break-up`)
}

/** Where Accept album puts one member, and what replacing a library track there does. */
export type AlbumLibraryRow = {
  member_id: string
  file_name: string
  target_path: string
  exists: boolean
  pid_changes: boolean | null
  album_pid_changes: boolean | null
  pid_reason: string | null
  replace_verdict: string | null
  track_number_taken: boolean
}

export function checkAlbumLibrary(id: string): Promise<{ rows: AlbumLibraryRow[] }> {
  return apiPost(`${albumPath(id)}/library-check`)
}

/** Edit tags: store every edit (empty ones: Undo my changes). */
export function editAlbumTags(id: string, edits: AlbumTagEdits): Promise<IncomingAlbumDetail> {
  return apiPut<IncomingAlbumDetail>(`${albumPath(id)}/tag-edits`, edits)
}

/** Tag by hand: drop the Release for a form prefilled from the files. */
export function startTagByHand(id: string): Promise<IncomingAlbumDetail> {
  return apiPost<IncomingAlbumDetail>(`${albumPath(id)}/tag-by-hand`)
}

export function saveTagByHand(id: string, hand: HandTags): Promise<IncomingAlbumDetail> {
  return apiPut<IncomingAlbumDetail>(`${albumPath(id)}/tag-by-hand`, hand)
}

/** Accept album (also Try again); `force` is Replace anyway. */
export function acceptAlbum(id: string, force = false): Promise<IncomingAlbumDetail> {
  return apiPost<IncomingAlbumDetail>(`${albumPath(id)}/accept`, { force })
}

/** Accept album's progress; still answers once every file is in and the album is gone. */
export function getAlbumAccept(id: string): Promise<AlbumAccept> {
  return apiGet<AlbumAccept>(`${albumPath(id)}/accept`)
}

export function rejectAlbum(id: string): Promise<{ status: string }> {
  return apiPost(`${albumPath(id)}/reject`)
}

export function undoRejectAlbum(id: string): Promise<{ status: string }> {
  return apiPost(`${albumPath(id)}/undo-reject`)
}

/** An Incoming album in Recently handled: `tracks` of `total` accepted, or rejected. */
export type HandledAlbum = {
  id: string
  action: 'accepted' | 'rejected'
  album: string | null
  tracks: number
  total: number
  member_ids: string[]
  handled_at: string
}

export function listHandledAlbums(): Promise<HandledAlbum[]> {
  return apiGet<HandledAlbum[]>('/importer/albums/handled')
}

export function getImporterStatus(): Promise<ImporterStatus> {
  return apiGet<ImporterStatus>('/importer/status')
}

export function acceptPending(
  id: string,
  candidateId: string | null,
  opts: { force?: boolean; tagsOverride?: TagsOverride } = {},
): Promise<PendingImport> {
  return apiPost<PendingImport>(`/importer/pending/${id}/accept`, {
    candidate_id: candidateId,
    force: opts.force ?? false,
    tags_override: opts.tagsOverride,
  })
}

export function rejectPending(id: string): Promise<PendingImport> {
  return apiPost<PendingImport>(`/importer/pending/${id}/reject`)
}

/** Undo a Reject: moves the file back and makes the Incoming track reviewable again. */
export function undoReject(id: string): Promise<PendingImport> {
  return apiPost<PendingImport>(`/importer/pending/${id}/undo-reject`)
}

/** Recently handled: Incoming tracks accepted or rejected in the last 7 days, newest first. */
export function listRecentlyHandled(): Promise<PendingImport[]> {
  return apiGet<PendingImport[]>('/importer/handled')
}

/** Re-run matching for an errored Incoming track; it goes back to still-matching. */
export function retryPending(id: string): Promise<PendingImport> {
  return apiPost<PendingImport>(`/importer/pending/${id}/retry`)
}

export function searchCandidates(id: string, query: string): Promise<PendingImport> {
  return apiPost<PendingImport>(`/importer/pending/${id}/search`, { query })
}

export function rescanImportFolder(): Promise<{ status: string }> {
  return apiPost<{ status: string }>('/importer/rescan')
}

/** Sends one file of an upload into the import folder, as the raw request body (XHR, for its
 * upload progress). `path` is its path inside the upload; `uploadId` ties one upload's files
 * together. Resolves with where it landed; rejects with an ApiError, or an AbortError when
 * `signal` aborts (the server then deletes the partial file). */
export function uploadToImportFolder(
  uploadId: string,
  path: string,
  file: Blob,
  onProgress: (sentBytes: number) => void,
  signal: AbortSignal,
): Promise<{ path: string }> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    const url = `/api/importer/uploads/${encodeURIComponent(uploadId)}?path=${encodeURIComponent(path)}`
    xhr.open('PUT', url)
    xhr.upload.onprogress = (event) => onProgress(event.loaded)
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) resolve(JSON.parse(xhr.responseText))
      else reject(new ApiError(xhr.status, xhr.responseText || `request failed: ${xhr.status}`))
    }
    xhr.onerror = () => reject(new Error('The upload lost its connection to the server.'))
    const abort = () => xhr.abort()
    xhr.onabort = () => reject(new DOMException('Upload cancelled', 'AbortError'))
    if (signal.aborted) {
      reject(new DOMException('Upload cancelled', 'AbortError'))
      return
    }
    signal.addEventListener('abort', abort, { once: true })
    xhr.onloadend = () => signal.removeEventListener('abort', abort)
    xhr.send(file)
  })
}

/** URL the player streams an Incoming track from (supports range requests for seeking). */
export function pendingAudioUrl(id: string): string {
  return `/api/importer/pending/${encodeURIComponent(id)}/audio`
}

/** URL of an Incoming track's current Embedded cover (only when `has_embedded_cover`). */
export function pendingCoverUrl(id: string): string {
  return `/api/importer/pending/${encodeURIComponent(id)}/cover`
}

/** URL of the Folder cover in the album folder Accept would put the track in: the Candidate
 * `candidateId` plus any manual-edit tags (only when the library target names a `folder_cover`). */
export function folderCoverUrl(id: string, candidateId: string, tagsOverride?: TagsOverride | null): string {
  const params = new URLSearchParams({ candidate_id: candidateId })
  if (tagsOverride) params.set('tags', JSON.stringify(tagsOverride))
  return `/api/importer/pending/${encodeURIComponent(id)}/folder-cover?${params}`
}

/** URL of an Incoming track's stored Chosen cover (only when `chosen_cover` is set). `version`
 * (e.g. `updated_at`) makes a new pick load afresh instead of from the browser cache. */
export function chosenCoverUrl(id: string, version: string): string {
  return `/api/importer/pending/${encodeURIComponent(id)}/chosen-cover?v=${encodeURIComponent(version)}`
}

/** Which cover to make the Chosen cover. `url` takes any image link, `source` naming where it
 * came from. */
export type CoverPick =
  | { kind: 'embedded' }
  | { kind: 'folder'; candidate_id: string; tags_override?: TagsOverride | null }
  | { kind: 'candidate'; candidate_id: string }
  | LinkPick

/** Pick the Chosen cover. The server downloads and checks it at once; a bad image is a 422 whose
 * detail is meant for the user. */
export function chooseCover(id: string, pick: CoverPick): Promise<PendingImport> {
  return apiPut<PendingImport>(`/importer/pending/${encodeURIComponent(id)}/chosen-cover`, pick)
}

/** Upload an image file as the Chosen cover. The server checks it's a JPEG or PNG within the size
 * cap; otherwise a 422 whose detail is meant for the user. */
export function uploadChosenCover(id: string, file: File): Promise<PendingImport> {
  const form = new FormData()
  form.append('file', file)
  return apiPutForm<PendingImport>(`/importer/pending/${encodeURIComponent(id)}/chosen-cover/upload`, form)
}

/** Album covers from iTunes, Deezer, the Cover Art Archive and Discogs (with a token). */
export function searchCovers(query: string): Promise<CoverSearchAnswer> {
  return apiGet(`/importer/cover-search?q=${encodeURIComponent(query)}`)
}

/** "Use default": drop the Chosen cover. */
export function clearChosenCover(id: string): Promise<PendingImport> {
  return apiDelete<PendingImport>(`/importer/pending/${encodeURIComponent(id)}/chosen-cover`)
}

/** Cover art mode (GLOSSARY.md): where Accept keeps cover art. */
export { getCoverArtMode, type CoverArtMode } from '../../shared/covers'

/** Where Accept would put an Incoming track, and whether that replaces a library track. */
export type LibraryTarget = {
  target_path: string
  exists: boolean
  /** Navidrome PID verdicts for replacing the existing file, the track's and its album's; null
   * when nothing exists there or its tags can't be read. Only the album's reaches the user
   * (`replace_verdict`); `pid_reason` has both. */
  pid_changes: boolean | null
  album_pid_changes: boolean | null
  pid_reason: string | null
  /** What replacing the existing file does, in plain words: the backend's text, word for word the
   * 409's after the path. Null when nothing exists there. */
  replace_verdict: string | null
  /** File name of the Folder cover in that album folder (served at `folderCoverUrl`); null when the
   * folder doesn't exist yet or has none. */
  folder_cover: string | null
}

/** Pre-Accept "already in library" check for the selected Candidate / manual-edit tags. */
export function checkLibraryTarget(
  id: string,
  candidateId: string | null,
  tagsOverride?: TagsOverride,
): Promise<LibraryTarget> {
  return apiPost<LibraryTarget>(`/importer/pending/${id}/library-target`, {
    candidate_id: candidateId,
    tags_override: tagsOverride,
  })
}
