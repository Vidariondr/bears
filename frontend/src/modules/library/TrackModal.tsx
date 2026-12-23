import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { ApiError } from '../../shared/api'
import { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from '../../shared/controls'
import { DIALOG_CLASS, useBackdropClose } from '../../shared/dialog'
import { errorDetail } from '../../shared/errorDetail'
import { audioEditorLink, useEnabledModules } from '../../shared/modules'
import {
  getTrack,
  previewTrackEdit,
  redownloadTrack,
  saveTrackEdit,
  type EditPreview,
  type PlayableTrack,
  type TrackDetail,
} from './api'
import { MoveToAlbum } from './MoveToAlbum'
import { trackLength } from '../../shared/trackLength'
import { TRACK_FIELDS, formChanges, formFromTags, invalidFields, type TrackForm } from './trackForm'

const PREVIEW_DELAY_MS = 300
/** Why "Send to audio editor" is off during a Pending move (the editor's own words for it). */
// The audio editor's reason for a track with a Pending move (`WAITING` in
// backend/bears/core/library_edits/audio.py): the Library's track sends only `pending_move`, not
// the reason, so keep the two in step.
const PENDING_MOVE_REASON = 'Waiting for Navidrome to rescan'

type Props = {
  trackId: number
  onClose: () => void
  /** A save went through: the table and Recent edits should reload. */
  onSaved: () => void
  playingId: number | null
  onPlay: (track: PlayableTrack) => void
}

/**
 * The track view: every tag Bears writes as an input, changed ones marked. Save runs the
 * Library edit engine: no prompt when Navidrome's ids stay, the backend's plain-words warning
 * otherwise. A native <dialog>: Esc, Cancel and a click outside close it, asking first when
 * there are unsaved changes. Read-only while the track waits on a Pending move.
 */
export function TrackModal({ trackId, onClose, onSaved, playingId, onPlay }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [track, setTrack] = useState<TrackDetail | null>(null)
  const [form, setForm] = useState<TrackForm | null>(null)
  const [preview, setPreview] = useState<EditPreview | null>(null)
  const [confirming, setConfirming] = useState<EditPreview | null>(null)
  const [discarding, setDiscarding] = useState(false)
  // Where Discard goes when leaving the modal for another page (Send to audio editor).
  const [leavingTo, setLeavingTo] = useState<string | null>(null)
  const navigate = useNavigate()
  const [moving, setMoving] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [redownload, setRedownload] = useState<'idle' | 'busy' | 'requested'>('idle')

  async function requestRedownload() {
    setRedownload('busy')
    try {
      await redownloadTrack(trackId)
      setRedownload('requested')
      onSaved() // the track's row shows "Redownload requested"
    } catch (err) {
      setRedownload('idle')
      setError(errorDetail(err))
    }
  }

  useEffect(() => {
    dialogRef.current?.showModal()
  }, [])

  useEffect(() => {
    let live = true
    getTrack(trackId)
      .then((loaded) => {
        if (!live) return
        setTrack(loaded)
        setForm(formFromTags(loaded.tags))
      })
      .catch((err) => {
        if (live) setError(errorDetail(err))
      })
    return () => {
      live = false
    }
  }, [trackId])

  const changes = useMemo(() => (track && form ? formChanges(track.tags, form) : {}), [track, form])
  const changedKeys = Object.keys(changes)
  const invalid = form ? invalidFields(form) : []
  const readOnly = track?.pending_move != null
  const dirty = changedKeys.length > 0
  const editorLink = audioEditorLink(trackId, useEnabledModules())

  // Live preview: where the file would move and what Navidrome makes of it, once typing pauses.
  const changesKey = JSON.stringify(changes)
  useEffect(() => {
    setPreview(null)
    if (!track || changesKey === '{}' || invalid.length > 0) return
    let live = true
    const timer = setTimeout(() => {
      previewTrackEdit(track.id, JSON.parse(changesKey))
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
  }, [track, changesKey, invalid.length])

  function close() {
    dialogRef.current?.close()
  }

  function requestClose() {
    if (dirty && !busy) setDiscarding(true)
    else close()
  }

  const backdropClose = useBackdropClose(requestClose)

  async function commit(confirm: string | null) {
    if (!track) return
    setBusy(true)
    setError(null)
    try {
      await saveTrackEdit(track.id, changes, confirm)
      onSaved()
      close()
    } catch (err) {
      if (err instanceof ApiError && err.code === 'confirmation_needed') {
        // Something changed since the preview: ask again with the current one.
        setConfirming(await previewTrackEdit(track.id, changes).catch(() => null))
      } else {
        setConfirming(null)
        setError(errorDetail(err))
      }
    } finally {
      setBusy(false)
    }
  }

  async function save() {
    if (!track) return
    setBusy(true)
    setError(null)
    let shown: EditPreview
    try {
      shown = await previewTrackEdit(track.id, changes)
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

  const title = track?.tags.title ?? 'Track'
  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="track-modal-title"
      onClose={onClose}
      onCancel={(e) => {
        e.preventDefault()
        requestClose()
      }}
      {...backdropClose}
      className={`${DIALOG_CLASS} md:w-[min(48rem,calc(100vw-2rem))]`}
    >
      <form
        className="space-y-3 p-4"
        onSubmit={(e) => {
          e.preventDefault()
          if (dirty && !readOnly && invalid.length === 0) void save()
        }}
      >
        <div className="flex items-start justify-between gap-2">
          <h2 id="track-modal-title" className="min-w-0 font-semibold break-words">
            {title}
          </h2>
          {track && (
            <button
              type="button"
              aria-label={`Play ${title}`}
              aria-pressed={playingId === track.id}
              onClick={() => onPlay({ id: track.id, format: track.format, title: track.tags.title, artist: track.tags.artist })}
              className={BUTTON_SECONDARY}
            >
              ▶ Play
            </button>
          )}
        </div>

        {!track || !form ? (
          error ? <p className="text-sm text-danger">{error}</p> : <p className="text-sm text-muted">Loading…</p>
        ) : moving ? (
          <MoveToAlbum
            track={track}
            onMoved={() => {
              onSaved()
              close()
            }}
            onBack={() => setMoving(false)}
          />
        ) : (
          <>
            {readOnly && (
              <p role="status" className="rounded border border-warning/60 bg-warning/10 p-2 text-sm">
                Moving after Navidrome scan to <code className="break-all">{track.pending_move}</code>. You can edit
                this track once it has moved.
              </p>
            )}
            <fieldset disabled={readOnly || busy} className="grid grid-cols-1 gap-x-3 gap-y-2 sm:grid-cols-2">
              {TRACK_FIELDS.map(({ key, label, wide }) => {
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
                      inputMode={['track', 'disc', 'year'].includes(key) ? 'numeric' : undefined}
                      aria-invalid={bad || undefined}
                      onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                      className={`${INPUT} mt-0.5 w-full px-2 py-1 ${changed ? 'border-accent' : ''} ${bad ? 'border-danger' : ''}`}
                    />
                  </label>
                )
              })}
            </fieldset>
            {invalid.length > 0 && <p className="text-sm text-danger">Track, disc and year take whole numbers.</p>}

            {preview && !confirming && <PreviewNotes preview={preview} />}

            <dl className="grid grid-cols-[auto_1fr] gap-x-3 text-xs text-muted">
              <dt>File</dt>
              <dd className="break-all text-fg">{track.path}</dd>
              <dt>Format</dt>
              <dd className="uppercase">{track.format}</dd>
              {track.bitrate != null && (
                <>
                  <dt>Bitrate</dt>
                  <dd>{Math.round(track.bitrate / 1000)} kbps</dd>
                </>
              )}
              <dt>Length</dt>
              <dd>{trackLength(track.length)}</dd>
              {track.tags.isrc && (
                <>
                  <dt>ISRC</dt>
                  <dd>{track.tags.isrc}</dd>
                </>
              )}
            </dl>

            {error && <p className="text-sm text-danger">{error}</p>}

            {confirming ? (
              <div role="alert" className="space-y-2 rounded border border-warning/60 bg-warning/10 p-2 text-sm">
                {confirming.messages.map((m) => (
                  <p key={m}>{m}</p>
                ))}
                {confirming.moves_to && <MoveNote preview={confirming} />}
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
                <p>Discard your changes to this track?</p>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      close()
                      if (leavingTo) void navigate(leavingTo)
                    }}
                    className={BUTTON_PRIMARY}
                  >
                    Discard
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setDiscarding(false)
                      setLeavingTo(null)
                    }}
                    className={BUTTON_SECONDARY}
                  >
                    Keep editing
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex flex-wrap justify-end gap-2">
                <div className="mr-auto flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={readOnly || busy || dirty}
                    title={dirty ? 'Save or undo your changes first' : undefined}
                    onClick={() => setMoving(true)}
                    className={BUTTON_SECONDARY}
                  >
                    Move to album…
                  </button>
                  {editorLink && readOnly && (
                    // The audio editor doesn't open a track while it has a Pending move: its
                    // audio can't be replaced until Navidrome has rescanned.
                    <button type="button" disabled title={PENDING_MOVE_REASON} className={BUTTON_SECONDARY}>
                      Send to audio editor
                    </button>
                  )}
                  {editorLink && !readOnly && (
                    <Link
                      to={editorLink}
                      onClick={(e) => {
                        if (!dirty) return
                        e.preventDefault()
                        setLeavingTo(editorLink)
                        setDiscarding(true)
                      }}
                      className={BUTTON_SECONDARY}
                    >
                      Send to audio editor
                    </Link>
                  )}
                  {track.actions.includes('redownload') &&
                    (redownload === 'requested' ? (
                      <span role="status" className="text-sm text-muted">
                        Redownload requested
                      </span>
                    ) : (
                      <button
                        type="button"
                        disabled={redownload === 'busy'}
                        title="Download a new copy of this track's audio; you review it in the importer"
                        onClick={requestRedownload}
                        className={BUTTON_SECONDARY}
                      >
                        Redownload
                      </button>
                    ))}
                </div>
                <button type="button" onClick={requestClose} className={BUTTON_SECONDARY}>
                  Cancel
                </button>
                <button type="submit" disabled={!dirty || readOnly || busy || invalid.length > 0} className={BUTTON_PRIMARY}>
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

function MoveNote({ preview }: { preview: EditPreview }) {
  return (
    <p className="break-all">
      Will move to <code>{preview.moves_to}</code>
      {preview.move_waits && ' once Navidrome has rescanned'}.
    </p>
  )
}

/** The live preview under the fields: the move, Navidrome's verdict in plain words, and why
 * saving would be refused. */
function PreviewNotes({ preview }: { preview: EditPreview }) {
  return (
    <div aria-live="polite" className="space-y-1 text-sm">
      {preview.moves_to && (
        <div className="text-muted">
          <MoveNote preview={preview} />
        </div>
      )}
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
