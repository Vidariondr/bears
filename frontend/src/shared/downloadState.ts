/** A Download request's state on a track's row (the Library's, a Playlist's): requested,
 * waiting for a pick (on the Downloader page), waiting in import, or failed. */
export type DownloadState = {
  id: number
  status: 'requested' | 'waiting' | 'arrived' | 'failed'
  error: string | null
}

/** What a row says about its Download request. `requested` names the request while it's on its
 * way ("Redownload requested" on a Library track, "Requested" on a Playlist track). */
export function downloadStateLabel(status: DownloadState['status'], requested: string): string {
  if (status === 'waiting') return 'Waiting for a pick'
  if (status === 'arrived') return 'Waiting in import'
  if (status === 'failed') return 'Download failed'
  return requested
}
