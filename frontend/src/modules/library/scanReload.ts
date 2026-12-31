import type { ScanState } from './api'

/** What the album list does after a scan-state poll:
 * - `reload`: load the list again (a scan finished, or Getting tracklists did).
 * - `patch`: refresh the counts of the rows it shows, in place (Getting tracklists moved on).
 * - `none`: leave it. A running scan never reloads it: the first scan shows its progress screen
 *   instead of the list, and a later one shows its changes when it finishes. */
export type ScanListAction = 'reload' | 'patch' | 'none'

export function scanListAction(prev: ScanState | null, next: ScanState): ScanListAction {
  if (prev == null) return 'none' // the page's first poll: the list loads on its own
  if (next.finished_at !== prev.finished_at) return 'reload'
  // A scan that failed or was stopped keeps its `finished_at`, but its batches are in.
  if (prev.running && !next.running) return 'reload'
  if (prev.tracklists != null && next.tracklists == null) return 'reload'
  if (next.tracklists != null && next.tracklists.done !== prev.tracklists?.done) return 'patch'
  return 'none'
}

/** While the first scan reads the files, the Library shows its progress in place of the list. */
export function showsFirstScan(scan: ScanState | null): boolean {
  return scan != null && !scan.first_scan_done && scan.running
}

/** The bar's fill, 0 to 1, or null while the scan doesn't know its total yet. */
export function scanFraction(progress: { done: number; total: number | null } | null): number | null {
  if (progress == null || progress.total == null || progress.total <= 0) return null
  return Math.min(1, progress.done / progress.total)
}

/** Getting tracklists' row refresh, at most every `PATCH_EVERY_MS`: the polls come faster. */
export const PATCH_EVERY_MS = 5000

export function patchIsDue(lastPatchAt: number | null, now: number): boolean {
  return lastPatchAt == null || now - lastPatchAt >= PATCH_EVERY_MS
}
