import { apiGet, apiPost, apiPut } from '../../shared/api'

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
