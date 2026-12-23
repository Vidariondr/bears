import { apiGet } from '../../shared/api'

/** A Library track as the editor opens it (`GET /api/audio-editor/tracks/{id}`). */
export type EditorTrack = {
  id: number
  title: string | null
  artist: string | null
  /** The extension, e.g. "flac". */
  format: string
  /** Bits per second. */
  bitrate: number | null
  sample_rate: number | null
  channels: number | null
  /** Seconds. */
  length: number | null
  editable: boolean
  /** Why it isn't editable ("Waiting for Navidrome to rescan"). */
  reason: string | null
}

export function getEditorTrack(trackId: number): Promise<EditorTrack> {
  return apiGet<EditorTrack>(`/audio-editor/tracks/${trackId}`)
}

/** Trim silence's suggestion: where the audio actually begins and ends, in seconds (the whole
 * track when there's no silence to cut). */
export type Silence = { start: number; end: number }

export function getSilence(trackId: number): Promise<Silence> {
  return apiGet<Silence>(`/audio-editor/tracks/${trackId}/silence`)
}
