/** A Download request's state on a track's row (the Library's, a Playlist's): requested,
 * waiting in import, or failed. */
export type DownloadState = {
  id: number
  status: 'requested' | 'arrived' | 'failed'
  error: string | null
}

/** What a row says about its Download request. `requested` names the request while it's on its
 * way ("Redownload requested" on a Library track, "Requested" on a Playlist track). */
export function downloadStateLabel(status: DownloadState['status'], requested: string): string {
  if (status === 'arrived') return 'Waiting in import'
  if (status === 'failed') return 'Download failed'
  return requested
}
