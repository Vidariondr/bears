import { useState } from 'react'
import { undoReject, type PendingImport } from './api'
import { BUTTON_SECONDARY, FIELD_MAP } from './tagFields'

type Props = {
  /** Incoming tracks accepted or rejected in the last 7 days, newest first. */
  tracks: PendingImport[]
  /** An Undo put a rejected Incoming track back up for review; the page refreshes. */
  onRestored: () => void
}

function fileName(path: string): string {
  return path.split(/[\\/]/).pop() || path
}

// SQLite drops the timezone, so the backend's UTC timestamps can arrive without one.
function formatHandledAt(iso: string): string {
  const hasZone = /(Z|[+-]\d\d:?\d\d)$/.test(iso)
  return new Date(hasZone ? iso : `${iso}Z`).toLocaleString()
}

function statusLabel(status: string): string {
  if (status === 'rejected') return 'Rejected'
  if (status === 'accepted') return 'Accepted'
  return status
}

/** Collapsible list of recently handled Incoming tracks; rejected ones can be undone. */
export function RecentlyHandled({ tracks, onRestored }: Props) {
  const [open, setOpen] = useState(false)
  const [busyId, setBusyId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function undo(id: string) {
    setBusyId(id)
    setError(null)
    try {
      await undoReject(id)
      onRestored()
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="rounded border border-line">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between px-3 py-2 text-left font-semibold text-fg"
      >
        <span>Recently handled ({tracks.length})</span>
        <span aria-hidden="true">{open ? '▾' : '▸'}</span>
      </button>
      {open && (
        <div className="space-y-2 border-t border-line px-3 py-2">
          <p className="text-xs text-muted">Last 7 days. Rejected files are deleted after 7 days.</p>
          {error && <p className="text-sm text-danger">{error}</p>}
          {tracks.length === 0 ? (
            <p className="text-sm text-muted">Nothing handled in the last 7 days.</p>
          ) : (
            <ul className="divide-y divide-line ">
              {tracks.map((t) => (
                <li key={t.id} className="flex items-start justify-between gap-2 py-2">
                  <div className="min-w-0">
                    <p className="truncate text-sm" title={t.source_path}>
                      {fileName(t.source_path)}
                    </p>
                    <p className="text-xs text-muted">
                      {statusLabel(t.status)}
                      {t.handled_at && ` · ${formatHandledAt(t.handled_at)}`}
                    </p>
                    {t.status === 'accepted' && <AcceptedDetails track={t} />}
                  </div>
                  {t.status === 'rejected' && (
                    <button
                      type="button"
                      disabled={busyId !== null}
                      onClick={() => undo(t.id)}
                      title="Move the file back and review it again"
                      className={BUTTON_SECONDARY}
                    >
                      {busyId === t.id ? 'Undoing…' : 'Undo'}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}

/** The final tags Accept wrote and the library path it moved the file to. No Undo: changes to
 * library files belong to the tag editor. */
function AcceptedDetails({ track }: { track: PendingImport }) {
  if (!track.final_tags || !track.library_path) {
    return <p className="text-xs italic text-muted">Details not recorded</p>
  }
  const tags = track.final_tags
  const fields = FIELD_MAP.filter(({ candidateKey }) => tags[candidateKey] != null && tags[candidateKey] !== '')
  return (
    <div className="mt-1 space-y-1">
      <p className="break-all text-xs text-muted" title="Library path">
        → {track.library_path}
      </p>
      <dl className="grid grid-cols-[auto_1fr] gap-x-2 text-xs">
        {fields.map(({ label, candidateKey }) => (
          <div key={candidateKey} className="contents">
            <dt className="text-muted">{label}</dt>
            <dd className="truncate">{String(tags[candidateKey])}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

// FastAPI errors come back as `{"detail": "..."}`; fall back to the raw text.
function errorDetail(err: unknown): string {
  if (!(err instanceof Error)) return String(err)
  try {
    const parsed = JSON.parse(err.message)
    if (typeof parsed?.detail === 'string') return parsed.detail
  } catch {
    // not JSON
  }
  return err.message
}
