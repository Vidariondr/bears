import { apiGet, apiPost } from '../../shared/api'

export type TrackCandidate = {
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
  musicbrainz_albumid?: string | null
  fits_existing_album: boolean
  existing_album_track_count?: number | null
}

export type PendingImport = {
  id: string
  source_path: string
  status: string
  candidates: TrackCandidate[]
  chosen_index: number | null
  error: string | null
  created_at: string
  updated_at: string
}

export function listPending(): Promise<PendingImport[]> {
  return apiGet<PendingImport[]>('/importer/pending')
}

export function acceptPending(id: string, candidateIndex: number, force = false): Promise<PendingImport> {
  return apiPost<PendingImport>(`/importer/pending/${id}/accept`, {
    candidate_index: candidateIndex,
    force,
  })
}

export function rejectPending(id: string): Promise<PendingImport> {
  return apiPost<PendingImport>(`/importer/pending/${id}/reject`)
}

export function rescanImportFolder(): Promise<{ status: string }> {
  return apiPost<{ status: string }>('/importer/rescan')
}
