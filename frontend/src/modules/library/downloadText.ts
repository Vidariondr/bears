import { downloadStateLabel, type DownloadState } from '../../shared/downloadState'

/** What a row says about its Download request: a Redownload on a Library track's row, a Find
 * download on a Missing track's. */
export function downloadLabel(status: DownloadState['status'], row: 'track' | 'missing'): string {
  return downloadStateLabel(status, row === 'track' ? 'Redownload requested' : 'Download requested')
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
