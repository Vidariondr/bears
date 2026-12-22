import { apiGet, apiPost, apiPut } from '../../shared/api'

/** Whether Bears can reach slskd, and slskd is logged in to Soulseek. */
export type SlskdState = 'not_configured' | 'unreachable' | 'key_refused' | 'logged_out' | 'connected'

export type Connection = {
  slskd: SlskdState
  /** The slskd status in plain words, written by the backend. */
  message: string
  /** Downloads are checked against what they sound like: only with an AcoustID key set. */
  verification: boolean
}

export function getConnection(): Promise<Connection> {
  return apiGet<Connection>('/downloader/connection')
}

/** Where a request came from. */
export type RequestSource = 'redownload' | 'missing' | 'discovery'

/** A request's state on the Downloader page (the backend's `models.py`). */
export type RequestState =
  | 'queued'
  | 'searching'
  | 'queued-remote'
  | 'downloading'
  | 'verifying'
  | 'waiting-for-pick'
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

/** A new request for a failed one's track, skipping the files it tried. */
export function tryAgain(id: number): Promise<void> {
  return apiPost<void>(`/downloader/requests/${id}/try-again`)
}

/** The Settings page's Downloader settings. */
export type DownloaderSettings = {
  /** 1..10 */
  downloads_at_once: number
  /** 1..120 */
  stuck_timeout_minutes: number
  /** The Download sources, in the order requests try them. */
  source_order: Source[]
}

export function getDownloaderSettings(): Promise<DownloaderSettings> {
  return apiGet<DownloaderSettings>('/downloader/settings')
}

export function saveDownloaderSettings(values: Partial<DownloaderSettings>): Promise<DownloaderSettings> {
  return apiPut<DownloaderSettings>('/downloader/settings', values)
}
