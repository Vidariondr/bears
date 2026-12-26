import { useState } from 'react'
import { BUTTON_SECONDARY } from '../../shared/controls'
import type { ScanState } from './api'
import { lastScanned, scanChanges, tracklistsProgress } from './scanText'

type Props = {
  scan: ScanState | null
  /** A scan was just asked for and the state hasn't said "running" yet. */
  starting: boolean
  onRescan: (full: boolean) => void
}

/** Rescan (Full rescan as the secondary choice) and what the last scan found. */
export function ScanControl({ scan, starting, onRescan }: Props) {
  const [showUnreadable, setShowUnreadable] = useState(false)
  const scanning = starting || (scan?.running ?? false)
  return (
    <div className="space-y-1 text-right">
      <div className="flex flex-wrap items-center justify-end gap-2">
        {scan?.tracklists && (
          <p role="status" className="text-xs text-muted">
            {tracklistsProgress(scan.tracklists)}
          </p>
        )}
        {scan?.finished_at && (
          <p className="text-xs text-muted">
            {lastScanned(new Date(scan.finished_at), new Date())} · {scanChanges(scan)}
            {scan.unreadable > 0 && (
              <>
                {', '}
                <button
                  type="button"
                  aria-expanded={showUnreadable}
                  onClick={() => setShowUnreadable((v) => !v)}
                  className="text-warning underline decoration-dotted underline-offset-2 hover:decoration-solid"
                >
                  {scan.unreadable.toLocaleString('en-US')} unreadable
                </button>
              </>
            )}
          </p>
        )}
        <button type="button" disabled={scanning} onClick={() => onRescan(false)} className={BUTTON_SECONDARY}>
          {scanning ? 'Scanning…' : 'Rescan'}
        </button>
        <button
          type="button"
          disabled={scanning}
          onClick={() => onRescan(true)}
          title="Read every file's tags again, changed or not"
          className="text-xs text-muted underline-offset-2 hover:text-fg hover:underline disabled:opacity-50"
        >
          Full rescan
        </button>
      </div>
      {showUnreadable && scan && scan.unreadable_paths.length > 0 && (
        <ul aria-label="Unreadable files" className="ml-auto max-w-xl space-y-0.5 text-left text-xs break-all text-muted">
          {scan.unreadable_paths.map((path) => (
            <li key={path}>{path}</li>
          ))}
        </ul>
      )}
    </div>
  )
}
