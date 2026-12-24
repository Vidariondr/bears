import { apiGet, apiPost } from '../../shared/api'
import type { Cut } from './cut'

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

/** A saved Trim: `entry_id` is its edit in Recent edits (for Undo); `length` the new one, in
 * seconds. */
export type Trimmed = { entry_id: number; length: number | null }

/** Save a Trim of the track: the cut and fades rendered in the same format, every tag kept. */
export function saveTrim(trackId: number, cut: Cut): Promise<Trimmed> {
  return apiPost<Trimmed>(`/audio-editor/tracks/${trackId}/trim`, {
    start: cut.start,
    end: cut.end,
    fade_in: cut.fadeIn,
    fade_out: cut.fadeOut,
  })
}

/** What undoing an edit would do (the Library's Undo preview, through this module's router). */
export type UndoPreview = {
  verdict: 'unchanged' | 'changes' | 'unknown'
  messages: string[]
  /** Why Undo would be refused (changed outside Bears, ...): plain words. */
  blocked: string[]
  confirm: string | null
}

export function previewUndo(entryId: number): Promise<UndoPreview> {
  return apiPost<UndoPreview>(`/audio-editor/edits/${entryId}/undo`, { dry_run: true })
}

export function undoEdit(entryId: number, confirm: string | null = null): Promise<{ entry_id: number }> {
  return apiPost(`/audio-editor/edits/${entryId}/undo`, { confirm })
}
