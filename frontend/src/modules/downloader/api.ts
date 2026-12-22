import { apiGet } from '../../shared/api'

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
