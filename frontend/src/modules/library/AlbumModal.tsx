import { useEffect, useMemo, useRef, useState } from 'react'
import { AlbumComment } from '../../shared/AlbumComment'
import { ApiError } from '../../shared/api'
import { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from '../../shared/controls'
import { DIALOG_CLASS, useBackdropClose } from '../../shared/dialog'
import { errorDetail } from '../../shared/errorDetail'
import {
  getAlbumFields,
  previewAlbumEdit,
  saveAlbumEdit,
  type AlbumEditPreview,
  type AlbumEdited,
  type AlbumFields,
} from './api'
import { ALBUM_FIELDS, MIXED, albumFormChanges, albumFormFromFields, invalidAlbumFields, type AlbumForm } from './albumForm'

const PREVIEW_DELAY_MS = 300

type Props = {
  albumId: number
  /** The album's name, for the heading while its fields load. */
  name: string | null
  /** The album's release comment, shown after its name. */
  comment: string | null
  onClose: () => void
  /** A save went through (the album may have a new id): the table and Recent edits reload. */
  onSaved: (done: AlbumEdited) => void
}

/**
 * Edit album: the album-level fields of every track at once, all or none. A field the tracks
 * disagree on shows "(mixed)" and is left alone unless something is typed in. Save runs the
 * Library edit engine like the track modal: one prompt when Navidrome's ids change, one Undo
 * entry, every file that changes path moved after Navidrome's rescan.
 */
export function AlbumModal({ albumId, name, comment, onClose, onSaved }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [fields, setFields] = useState<AlbumFields | null>(null)
  const [form, setForm] = useState<AlbumForm | null>(null)
  const [preview, setPreview] = useState<AlbumEditPreview | null>(null)
  const [confirming, setConfirming] = useState<AlbumEditPreview | null>(null)
  const [discarding, setDiscarding] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    dialogRef.current?.showModal()
  }, [])

  useEffect(() => {
    let live = true
    getAlbumFields(albumId)
      .then((loaded) => {
        if (!live) return
        setFields(loaded)
        setForm(albumFormFromFields(loaded))
      })
      .catch((err) => {
        if (live) setError(errorDetail(err))
      })
    return () => {
      live = false
    }
  }, [albumId])

  const changes = useMemo(() => (fields && form ? albumFormChanges(fields, form) : {}), [fields, form])
  const changedKeys = Object.keys(changes)
  const invalid = form ? invalidAlbumFields(form) : []
  const dirty = changedKeys.length > 0

  const changesKey = JSON.stringify(changes)
  // A save under way previews for itself: a live preview still waiting would fire after a
  // rename has given the album a new id, and 404 on the old one.
  const saving = busy || confirming !== null
  useEffect(() => {
    if (saving) return
    setPreview(null)
    if (changesKey === '{}' || invalid.length > 0) return
    let live = true
    const timer = setTimeout(() => {
      previewAlbumEdit(albumId, JSON.parse(changesKey))
        .then((shown) => {
          if (live) setPreview(shown)
        })
        .catch(() => {
          // Save previews again and shows the error.
        })
    }, PREVIEW_DELAY_MS)
    return () => {
      live = false
      clearTimeout(timer)
    }
  }, [albumId, changesKey, invalid.length, saving])

  function close() {
    dialogRef.current?.close()
  }

  function requestClose() {
    if (dirty && !busy) setDiscarding(true)
    else close()
  }

  const backdropClose = useBackdropClose(requestClose)

  async function commit(confirm: string | null) {
    setBusy(true)
    setError(null)
    try {
      onSaved(await saveAlbumEdit(albumId, changes, confirm))
      close()
    } catch (err) {
      if (err instanceof ApiError && err.code === 'confirmation_needed') {
        setConfirming(await previewAlbumEdit(albumId, changes).catch(() => null))
      } else {
        setConfirming(null)
        setError(errorDetail(err))
      }
    } finally {
      setBusy(false)
    }
  }

  async function save() {
    setBusy(true)
    setError(null)
    let shown: AlbumEditPreview
    try {
      shown = await previewAlbumEdit(albumId, changes)
    } catch (err) {
      setError(errorDetail(err))
      setBusy(false)
      return
    }
    setBusy(false)
    setPreview(shown)
    if (shown.blocked.length) setError(shown.blocked[0])
    else if (shown.verdict === 'unchanged') await commit(null)
    else setConfirming(shown)
  }

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="album-modal-title"
      onClose={onClose}
      onCancel={(e) => {
        e.preventDefault()
        requestClose()
      }}
      {...backdropClose}
      className={`${DIALOG_CLASS} md:w-[min(40rem,calc(100vw-2rem))]`}
    >
      <form
        className="space-y-3 p-4"
        onSubmit={(e) => {
          e.preventDefault()
          if (dirty && invalid.length === 0) void save()
        }}
      >
        <h2 id="album-modal-title" className="min-w-0 font-semibold break-words">
          Edit album{name ? ` “${name}”` : ''}
          {name && <AlbumComment comment={comment} />}
        </h2>

        {!fields || !form ? (
          error ? <p className="text-sm text-danger">{error}</p> : <p className="text-sm text-muted">Loading…</p>
        ) : (
          <>
            <p className="text-xs text-muted">Saved on every track of the album, or on none.</p>
            <fieldset disabled={busy} className="grid grid-cols-1 gap-x-3 gap-y-2 sm:grid-cols-2">
              {ALBUM_FIELDS.map(({ key, label, wide }) => {
                const changed = key in changes
                const bad = invalid.includes(key)
                return (
                  <label key={key} className={`block text-xs ${wide ? 'sm:col-span-2' : ''}`}>
                    <span className={changed ? 'font-semibold text-accent' : 'text-muted'}>
                      {label}
                      {changed && <span className="sr-only"> (changed)</span>}
                    </span>
                    <input
                      value={form[key]}
                      placeholder={fields[key].mixed ? MIXED : undefined}
                      inputMode={key === 'year' ? 'numeric' : undefined}
                      aria-invalid={bad || undefined}
                      onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                      className={`${INPUT} mt-0.5 w-full px-2 py-1 ${changed ? 'border-accent' : ''} ${bad ? 'border-danger' : ''}`}
                    />
                  </label>
                )
              })}
            </fieldset>
            {invalid.length > 0 && <p className="text-sm text-danger">Year takes a whole number.</p>}

            {preview && !confirming && <AlbumPreviewNotes preview={preview} />}

            {error && <p className="text-sm text-danger">{error}</p>}

            {confirming ? (
              <div role="alert" className="space-y-2 rounded border border-warning/60 bg-warning/10 p-2 text-sm">
                {confirming.messages.map((m) => (
                  <p key={m}>{m}</p>
                ))}
                <MovingNote preview={confirming} />
                <div className="flex gap-2">
                  <button type="button" disabled={busy} onClick={() => commit(confirming.confirm)} className={BUTTON_PRIMARY}>
                    {busy ? 'Saving…' : 'Save anyway'}
                  </button>
                  <button type="button" disabled={busy} onClick={() => setConfirming(null)} className={BUTTON_SECONDARY}>
                    Back
                  </button>
                </div>
              </div>
            ) : discarding ? (
              <div role="alert" className="space-y-2 rounded border border-warning/60 bg-warning/10 p-2 text-sm">
                <p>Discard your changes to this album?</p>
                <div className="flex gap-2">
                  <button type="button" onClick={close} className={BUTTON_PRIMARY}>
                    Discard
                  </button>
                  <button type="button" onClick={() => setDiscarding(false)} className={BUTTON_SECONDARY}>
                    Keep editing
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex flex-wrap justify-end gap-2">
                <button type="button" onClick={requestClose} className={BUTTON_SECONDARY}>
                  Cancel
                </button>
                <button type="submit" disabled={!dirty || busy || invalid.length > 0} className={BUTTON_PRIMARY}>
                  {busy ? 'Saving…' : dirty ? `Save ${changedKeys.length} change${changedKeys.length === 1 ? '' : 's'}` : 'Save'}
                </button>
              </div>
            )}
          </>
        )}
      </form>
    </dialog>
  )
}

function MovingNote({ preview }: { preview: AlbumEditPreview }) {
  if (!preview.moving) return null
  const files = preview.moving === 1 ? '1 file moves' : `${preview.moving} files move`
  return (
    <p className="break-all">
      {files}
      {preview.moves_to && (
        <>
          {' '}
          (to <code>{preview.moves_to.split('/').slice(0, -1).join('/') || preview.moves_to}</code>)
        </>
      )}
      {preview.move_waits && ' once Navidrome has rescanned'}.
    </p>
  )
}

function AlbumPreviewNotes({ preview }: { preview: AlbumEditPreview }) {
  return (
    <div aria-live="polite" className="space-y-1 text-sm">
      <div className="text-muted">
        <MovingNote preview={preview} />
      </div>
      {preview.messages.map((m) => (
        <p key={m} className={preview.verdict === 'unchanged' ? 'text-muted' : 'text-warning'}>
          {m}
        </p>
      ))}
      {preview.blocked.map((m) => (
        <p key={m} className="text-danger">
          {m}
        </p>
      ))}
    </div>
  )
}
