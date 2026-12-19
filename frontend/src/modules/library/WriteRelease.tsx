import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { ApiError } from '../../shared/api'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from '../../shared/controls'
import { DIALOG_CLASS, useBackdropClose } from '../../shared/dialog'
import { errorDetail } from '../../shared/errorDetail'
import { previewWriteRelease, writeRelease, type AlbumEdited, type WriteReleasePreview } from './api'

type Props = {
  albumId: number
  /** The ids are in the files (the album has a new id, its link now comes from the tags). */
  onWritten: (done: AlbumEdited) => void
}

/** "Write Release to files" on an album linked by hand to a MusicBrainz Release, and its dialog:
 * what the write does to Navidrome (the album's star moves to the new album id), which tracks
 * get a release track id and which only the album id, then "Write". */
export function WriteRelease({ albumId, onWritten }: Props) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <button type="button" aria-haspopup="dialog" onClick={() => setOpen(true)} className={BUTTON_SECONDARY}>
        Write Release to files
      </button>
      {open &&
        createPortal(
          <WriteReleaseDialog albumId={albumId} onWritten={onWritten} onClose={() => setOpen(false)} />,
          document.body,
        )}
    </>
  )
}

function WriteReleaseDialog({ albumId, onWritten, onClose }: Props & { onClose: () => void }) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const backdropClose = useBackdropClose()
  const [preview, setPreview] = useState<WriteReleasePreview | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    dialogRef.current?.showModal()
  }, [])

  useEffect(() => {
    let live = true
    previewWriteRelease(albumId)
      .then((shown) => {
        if (live) setPreview(shown)
      })
      .catch((err) => {
        if (live) setError(errorDetail(err))
      })
    return () => {
      live = false
    }
  }, [albumId])

  async function write() {
    if (!preview) return
    setBusy(true)
    setError(null)
    try {
      const done = await writeRelease(albumId, preview.confirm)
      dialogRef.current?.close()
      onWritten(done)
    } catch (err) {
      // The files changed since the preview: show the new one to confirm again.
      if (err instanceof ApiError && err.code === 'confirmation_needed') {
        setPreview(await previewWriteRelease(albumId).catch(() => preview))
      }
      setError(errorDetail(err))
    } finally {
      setBusy(false)
    }
  }

  const moving = preview?.moving ?? 0
  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="write-release-title"
      onClose={onClose}
      {...backdropClose}
      className={DIALOG_CLASS}
    >
      <div className="space-y-3 p-4 text-sm">
        <h2 id="write-release-title" className="font-semibold">
          Write Release to files
        </h2>
        <p className="text-muted">
          Writes the Release's MusicBrainz ids into every track of the album: nothing else in the tags changes.
        </p>
        {!preview ? (
          !error && <p className="text-muted">Loading…</p>
        ) : (
          <div aria-live="polite" className="space-y-1">
            {preview.messages.map((m) => (
              <p key={m} className={preview.verdict === 'unchanged' ? 'text-muted' : 'text-warning'}>
                {m}
              </p>
            ))}
            {preview.notes.map((m) => (
              <p key={m}>{m}</p>
            ))}
            {moving > 0 && (
              <p className="break-all text-muted">
                {moving === 1 ? '1 file moves' : `${moving} files move`}
                {preview.move_waits && ' once Navidrome has rescanned'}.
              </p>
            )}
            {preview.blocked.map((m) => (
              <p key={m} className="text-danger">
                {m}
              </p>
            ))}
          </div>
        )}
        {error && <p className="text-danger">{error}</p>}
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" onClick={() => dialogRef.current?.close()} className={BUTTON_SECONDARY}>
            Cancel
          </button>
          <button
            type="button"
            disabled={!preview || busy || preview.blocked.length > 0}
            onClick={write}
            className={BUTTON_PRIMARY}
          >
            {busy ? 'Writing…' : 'Write'}
          </button>
        </div>
      </div>
    </dialog>
  )
}
