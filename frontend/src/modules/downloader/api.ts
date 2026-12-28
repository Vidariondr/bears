import { type AcoustidStatus, apiDelete, apiGet, apiPost, apiPut, apiPutForm } from '../../shared/api'

/** Whether Bears can reach slskd, and slskd is logged in to Soulseek. */
export type SlskdState = 'not_configured' | 'unreachable' | 'key_refused' | 'logged_out' | 'connected'

export type Connection = {
  slskd: SlskdState
  /** The connection status in plain words, written by the backend. */
  message: string
  /** How to fix it, naming slskd and its settings (shown as a tooltip); null when connected. */
  detail: string | null
  /** Downloads are checked against what they sound like: only while AcoustID is on. */
  verification: AcoustidStatus
}

export function getConnection(): Promise<Connection> {
  return apiGet<Connection>('/downloader/connection')
}

/** A point on the quality scale (best first), e.g. `{ id: 'flac-16', label: 'FLAC 16-bit' }`. */
export type QualityChoice = { id: string; label: string }

/** Soulseek files outside `quality_floor`..`quality_ceiling` are ignored. */
export type QualitySettings = {
  quality_floor: string
  quality_ceiling: string
  /** Best first. */
  quality_scale: QualityChoice[]
}

export function getQualitySettings(): Promise<QualitySettings> {
  return apiGet<QualitySettings>('/downloader/settings/quality')
}

export function saveQualitySettings(floor: string, ceiling: string): Promise<QualitySettings> {
  return apiPut<QualitySettings>('/downloader/settings/quality', {
    quality_floor: floor,
    quality_ceiling: ceiling,
  })
}

/** Where a request came from. */
export type RequestSource = 'redownload' | 'missing' | 'discovery' | 'pasted'

/** A request's state on the Downloader page (the backend's `models.py`). */
export type RequestState =
  | 'queued'
  | 'searching'
  | 'queued-remote'
  | 'downloading'
  | 'verifying'
  | 'waiting-for-pick'
  /** Every source ran out with Unverified downloads left: waits for Let through or Discard. */
  | 'ran-out'
  | 'sent'
  | 'failed'
  | 'cancelled'

/** A Download source. */
export type Source = 'soulseek' | 'youtube'

/** A YouTube video offered for a request waiting for a pick. */
export type YouTubeOption = {
  id: string
  title: string
  channel: string | null
  /** Seconds. */
  duration: number | null
  thumbnail: string | null
  /** Where to watch it. */
  url: string
  /** Found on YouTube Music. */
  music: boolean
}

export type CurrentAttempt = {
  peer: string | null
  /** The file name, without the peer's folders. */
  file: string
  /** e.g. "FLAC 16-bit", "MP3 320". */
  quality: string | null
}

/** One file tried for a request, for "What was tried". */
export type TriedFile = {
  source: 'soulseek' | 'youtube'
  peer: string | null
  /** The file name, without the peer's folders. */
  file: string
  quality: string | null
  /** How it ended, written by the backend; null while it runs. */
  outcome: string | null
}

/** A downloaded file that wasn't confirmed as the requested song, for Let through or Discard. */
export type UnverifiedDownload = {
  id: number
  file: string
  quality: string | null
  peer: string | null
  /** 'another-recording': it was heard as `heard_as`; 'unknown': nobody could tell. */
  reason: 'another-recording' | 'unknown'
  /** "Artist – Title", for another recording. */
  heard_as: string | null
}

export type DownloadRequest = {
  id: number
  artist: string
  title: string
  album: string | null
  /** Seconds. */
  duration: number | null
  origin: RequestSource
  state: RequestState
  /** The source it's on; null once past the last. */
  source: Source | null
  attempt: CurrentAttempt | null
  /** Every attempt, oldest first. */
  attempts: TriedFile[]
  /** Downloaded files that weren't confirmed as this song, oldest first. */
  unverified: UnverifiedDownload[]
  /** 0..1, while downloading. */
  progress: number | null
  /** Bytes per second, while downloading. */
  speed: number | null
  /** Why it failed, written by the backend. */
  error: string | null
  created_at: string
  finished_at: string | null
  /** The YouTube videos offered, once it reached YouTube. */
  youtube_options: YouTubeOption[] | null
}

export type Sections = {
  needs_you: DownloadRequest[]
  active: DownloadRequest[]
  queued: DownloadRequest[]
  /** Finished in the last 7 days, newest first. */
  finished: DownloadRequest[]
}

export function getRequests(): Promise<Sections> {
  return apiGet<Sections>('/downloader/requests')
}

export function cancelRequest(id: number): Promise<void> {
  return apiPost<void>(`/downloader/requests/${id}/cancel`)
}

/** Pick one of a waiting request's YouTube videos (by id) or a pasted link. */
export function pickRequest(id: number, pick: { option_id: string } | { url: string }): Promise<void> {
  return apiPost<void>(`/downloader/requests/${id}/pick`, pick)
}

/** What a pasted playlist would download, for the user to confirm. */
export type PlaylistConfirmation = {
  title: string
  /** The videos it would download. */
  count: number
  /** Private or removed: skipped. */
  unavailable: number
  /** Already on their way: skipped. */
  on_its_way: number
  /** The question to ask, written by the backend. */
  text: string
}

/** What a paste made: a video is requested at once (`made: 1`); a playlist only asks (`confirm`). */
export type Pasted = { made: number; confirm: PlaylistConfirmation | null }

/** Download a pasted YouTube video, or read a pasted playlist for its confirmation. A refusal is
 * a 4xx whose detail is for the user; a video already on its way is a 409 with `X-Error-Code:
 * on_its_way` and its `request_id`. */
export function pasteLink(url: string): Promise<Pasted> {
  return apiPost<Pasted>('/downloader/paste', { url })
}

/** Download every video of a confirmed playlist, in playlist order. */
export function pastePlaylist(url: string): Promise<Pasted> {
  return apiPost<Pasted>('/downloader/paste/playlist', { url })
}

/** A new request for a failed one's track, skipping the files it tried. */
export function tryAgain(id: number): Promise<void> {
  return apiPost<void>(`/downloader/requests/${id}/try-again`)
}

/** Send a file that wasn't confirmed to the importer anyway; the request ends. */
export function letThrough(requestId: number, unverifiedId: number): Promise<void> {
  return apiPost<void>(`/downloader/requests/${requestId}/unverified/${unverifiedId}/let-through`)
}

/** Where the page's player streams a file that wasn't confirmed (seekable). */
export function unverifiedAudioUrl(requestId: number, unverifiedId: number): string {
  return `/api/downloader/requests/${requestId}/unverified/${unverifiedId}/audio`
}

/** Delete a file that wasn't confirmed. */
export function discard(requestId: number, unverifiedId: number): Promise<void> {
  return apiPost<void>(`/downloader/requests/${requestId}/unverified/${unverifiedId}/discard`)
}

/** How many requests wait for the user, for the nav badge. */
export function getNeedsYouCount(): Promise<{ count: number }> {
  return apiGet<{ count: number }>('/downloader/needs-you')
}

/** The Settings page's Downloader settings. */
export type DownloaderSettings = {
  /** 1..10 */
  downloads_at_once: number
  /** 1..120 */
  stuck_timeout_minutes: number
  /** 1..10: how many YouTube videos a request is offered. */
  youtube_option_count: number
  /** The Download sources, in the order requests try them. */
  source_order: Source[]
  /** Whether a YouTube cookies file is uploaded. Read-only here: changed by the calls below. */
  youtube_cookies: boolean
}

export function getDownloaderSettings(): Promise<DownloaderSettings> {
  return apiGet<DownloaderSettings>('/downloader/settings')
}

export function saveDownloaderSettings(
  values: Partial<Omit<DownloaderSettings, 'youtube_cookies'>>,
): Promise<DownloaderSettings> {
  return apiPut<DownloaderSettings>('/downloader/settings', values)
}

/** Upload a YouTube cookies file (Netscape format); a 422 whose detail is meant for the user when
 * it isn't one. */
export function uploadYouTubeCookies(file: File): Promise<DownloaderSettings> {
  const form = new FormData()
  form.append('file', file)
  return apiPutForm<DownloaderSettings>('/downloader/settings/youtube-cookies', form)
}

export function removeYouTubeCookies(): Promise<DownloaderSettings> {
  return apiDelete<DownloaderSettings>('/downloader/settings/youtube-cookies')
}
