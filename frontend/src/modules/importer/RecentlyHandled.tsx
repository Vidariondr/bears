import { useRef, useState } from 'react'
import { undoReject, undoRejectAlbum, type HandledAlbum, type PendingImport } from './api'
import { handledAlbumText } from './albumActions'
import { DIALOG_CLASS, useBackdropClose } from '../../shared/dialog'
import { BUTTON_SECONDARY, FIELD_MAP } from './tagFields'

type Props = {
  /** Incoming tracks accepted or rejected in the last 7 days, newest first. */
  tracks: PendingImport[]
  /** Incoming albums accepted or rejected in the last 7 days: one entry each, standing for its
   * members (left out of `tracks` here). */
  albums: HandledAlbum[]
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

/**
 * "Recently handled (n)" button that opens a modal listing the recently handled Incoming tracks;
 * rejected ones can be undone from it. A native <dialog>, so Esc closes it and focus is trapped
 * and restored by the browser; a click on the backdrop closes it too.
 */
export function RecentlyHandled({ tracks: allTracks, albums, onRestored }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const backdropClose = useBackdropClose()
  const [busyId, setBusyId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const inAlbums = new Set(albums.flatMap((a) => a.member_ids))
  const tracks = allTracks.filter((t) => !inAlbums.has(t.id))
  const count = tracks.length + albums.length

  async function undo(id: string, album = false) {
    setBusyId(id)
    setError(null)
    try {
      await (album ? undoRejectAlbum(id) : undoReject(id))
      onRestored()
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setBusyId(null)
    }
  }

  function show() {
    setError(null)
    dialogRef.current?.showModal()
  }

  return (
    <>
      <button type="button" aria-haspopup="dialog" onClick={show} className={BUTTON_SECONDARY}>
        Recently handled ({count})
      </button>
      <dialog ref={dialogRef} aria-labelledby="recently-handled-title" {...backdropClose} className={DIALOG_CLASS}>
        <div className="space-y-2 p-4">
          <div className="flex items-center justify-between gap-2">
            <h2 id="recently-handled-title" className="font-semibold">
              Recently handled ({count})
            </h2>
            <button
              type="button"
              onClick={() => dialogRef.current?.close()}
              className={BUTTON_SECONDARY}
            >
              Close
            </button>
          </div>
          <p className="text-xs text-muted">Last 7 days. Rejected files are deleted after 7 days.</p>
          {error && <p className="text-sm text-danger">{error}</p>}
          {count === 0 ? (
            <p className="text-sm text-muted">Nothing handled in the last 7 days.</p>
          ) : (
            <ul className="divide-y divide-line ">
              {albums.map((a) => (
                <li key={`${a.action}-${a.id}`} data-handled-album={a.id} className="flex items-start justify-between gap-2 py-2">
                  <div className="min-w-0">
                    <p className="text-sm">{handledAlbumText(a)}</p>
                    <p className="text-xs text-muted">Incoming album · {formatHandledAt(a.handled_at)}</p>
                  </div>
                  {a.action === 'rejected' && (
                    <button
                      type="button"
                      disabled={busyId !== null}
                      onClick={() => undo(a.id, true)}
                      title="Move every file back and review the album again"
                      className={BUTTON_SECONDARY}
                    >
                      {busyId === a.id ? 'Undoing…' : 'Undo'}
                    </button>
                  )}
                </li>
              ))}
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
      </dialog>
    </>
  )
}

/** The final tags Accept wrote and the library path it moved the file to. No Undo: changes to
 * library files belong to the Library. */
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
