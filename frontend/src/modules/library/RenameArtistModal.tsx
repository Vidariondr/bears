import { useEffect, useRef, useState } from 'react'
import { AlbumComment } from '../../shared/AlbumComment'
import { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from '../../shared/controls'
import { DIALOG_CLASS, useBackdropClose } from '../../shared/dialog'
import { errorDetail } from '../../shared/errorDetail'
import { previewRenameArtist, renameArtist, type RenameArtistPreview } from './api'

const PREVIEW_DELAY_MS = 300
const NO_NAMES: string[] = []

type Props = {
  /** The artist as the Library credits it now. */
  name: string
  /** Other names renamed in the same edit (Use this spelling on an artist Spelled two ways). */
  also?: string[]
  /** The new name to start from (the kept spelling); the artist's own name otherwise. */
  initialName?: string
  onClose: () => void
  /** The rename went through: the table shows the new name and Recent edits reload. */
  onRenamed: (newName: string) => void
}

/**
 * Rename artist: every whole-name credit of the artist across the Library (artist, album artist,
 * "X feat. Old", Separate artists), all or none, with one Undo entry. Renaming onto a name the
 * Library already has merges the two. The preview lists every changed string by album; Rename
 * asks once, always, since the artist's own star in Navidrome is lost.
 */
export function RenameArtistModal({ name, also = NO_NAMES, initialName, onClose, onRenamed }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [newName, setNewName] = useState(initialName ?? name)
  const [preview, setPreview] = useState<RenameArtistPreview | null>(null)
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    dialogRef.current?.showModal()
  }, [])

  const target = newName.trim()
  const changed = target !== '' && [name, ...also].some((n) => n !== target)
  const shownNames = [name, ...also].map((n) => `“${n}”`).join(', ')

  useEffect(() => {
    setPreview(null)
    setConfirming(false)
    setError(null)
    if (!changed) return
    let live = true
    const timer = setTimeout(() => {
      previewRenameArtist(name, target, also)
        .then((shown) => {
          if (live) setPreview(shown)
        })
        .catch((err) => {
          if (live) setError(errorDetail(err))
        })
    }, PREVIEW_DELAY_MS)
    return () => {
      live = false
      clearTimeout(timer)
    }
  }, [name, also, target, changed])

  function close() {
    dialogRef.current?.close()
  }

  const backdropClose = useBackdropClose(() => {
    if (!busy) close()
  })

  async function rename() {
    if (!preview) return
    setBusy(true)
    setError(null)
    try {
      await renameArtist(name, target, preview.confirm, also)
      onRenamed(target)
      close()
    } catch (err) {
      setConfirming(false)
      setError(errorDetail(err))
      // The library may have changed under the preview: show it as it is now.
      previewRenameArtist(name, target, also)
        .then(setPreview)
        .catch(() => setPreview(null))
    } finally {
      setBusy(false)
    }
  }

  const blocked = preview ? preview.blocked.length > 0 : false

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="rename-artist-title"
      onClose={onClose}
      {...backdropClose}
      className={`${DIALOG_CLASS} md:w-[min(40rem,calc(100vw-2rem))]`}
    >
      <form
        className="space-y-3 p-4"
        onSubmit={(e) => {
          e.preventDefault()
          if (preview && !blocked) setConfirming(true)
        }}
      >
        <h2 id="rename-artist-title" className="min-w-0 font-semibold break-words">
          Rename artist {shownNames}
        </h2>
        <p className="text-xs text-muted">
          Every credit of this exact name across your library: artist, album artist, “… feat. {name}”, Separate
          artists. All or none, with one Undo.
        </p>
        <label className="block text-xs">
          <span className="text-muted">New name</span>
          <input
            value={newName}
            disabled={busy}
            onChange={(e) => setNewName(e.target.value)}
            className={`${INPUT} mt-0.5 w-full px-2 py-1`}
          />
        </label>

        {changed && !preview && !error && <p className="text-sm text-muted">Checking your library…</p>}
        {preview && <RenamePreview preview={preview} />}
        {error && <p className="text-sm text-danger">{error}</p>}

        {confirming && preview ? (
          <div role="alert" className="space-y-2 rounded border border-warning/60 bg-warning/10 p-2 text-sm">
            {preview.messages.map((m) => (
              <p key={m}>{m}</p>
            ))}
            <div className="flex gap-2">
              <button type="button" disabled={busy} onClick={rename} className={BUTTON_PRIMARY}>
                {busy ? 'Renaming…' : 'Rename anyway'}
              </button>
              <button type="button" disabled={busy} onClick={() => setConfirming(false)} className={BUTTON_SECONDARY}>
                Back
              </button>
            </div>
          </div>
        ) : (
          <div className="flex flex-wrap justify-end gap-2">
            <button type="button" onClick={close} className={BUTTON_SECONDARY}>
              Cancel
            </button>
            <button type="submit" disabled={!preview || blocked || busy} className={BUTTON_PRIMARY}>
              Rename
            </button>
          </div>
        )}
      </form>
    </dialog>
  )
}

function RenamePreview({ preview }: { preview: RenameArtistPreview }) {
  const strings = preview.albums.reduce((n, a) => n + a.changes.length, 0)
  return (
    <div aria-live="polite" className="space-y-2 text-sm">
      {preview.merges_with && (
        <p className="text-warning">
          Merges with <em>{preview.merges_with.name}</em> ({preview.merges_with.albums}{' '}
          {preview.merges_with.albums === 1 ? 'album' : 'albums'}).
        </p>
      )}
      <p className="text-muted">
        {strings} {strings === 1 ? 'credit changes' : 'credits change'} on {preview.albums.length}{' '}
        {preview.albums.length === 1 ? 'album' : 'albums'}
        {preview.moving > 0 &&
          `; ${preview.moving} ${preview.moving === 1 ? 'track moves' : 'tracks move'}${preview.move_waits ? ' once Navidrome has rescanned' : ''}`}
        .
      </p>
      <ul className="max-h-60 space-y-2 overflow-y-auto rounded border border-line p-2">
        {preview.albums.map((a) => (
          <li key={a.album_id ?? `${a.album_artist}|${a.album}`}>
            <p className="font-semibold break-words">
              {a.album ?? 'Unknown album'}
              <AlbumComment comment={a.album_comment} />
              {a.album_artist && <span className="font-normal text-muted"> · {a.album_artist}</span>}
            </p>
            <ul className="text-xs">
              {a.changes.map((c) => (
                <li key={`${c.old}→${c.new}`} className="break-words">
                  <span className="text-muted line-through">{c.old}</span> → {c.new}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
      {preview.blocked.map((m) => (
        <p key={m} className="text-danger">
          {m}
        </p>
      ))}
      {preview.clashes.length > 0 && (
        <ul className="text-xs text-danger">
          {preview.clashes.map((c) => (
            <li key={c.from} className="break-all">
              {c.from} → {c.to}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
