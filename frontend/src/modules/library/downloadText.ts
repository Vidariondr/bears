import type { DownloadState } from './api'

/** What a row says about its Download request: a Redownload on a Library track's row, a Find
 * download on a Missing track's. */
export function downloadLabel(status: DownloadState['status'], row: 'track' | 'missing'): string {
  if (status === 'arrived') return 'Waiting in import'
  if (status === 'failed') return 'Download failed'
  return row === 'track' ? 'Redownload requested' : 'Download requested'
}

/** How many Missing tracks "Find all missing" would request: those not already on their way
 * (a failed one is asked for again). */
export function findAllMissing(
  missing: { release_track_id: string | null; download: DownloadState | null }[],
): number {
  return missing.filter(
    (m) => m.release_track_id !== null && (m.download === null || m.download.status === 'failed'),
  ).length
}
