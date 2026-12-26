import { useEffect, useMemo, useState } from 'react'
import { Link, useBlocker, useSearchParams } from 'react-router'
import { ApiError } from '../../shared/api'
import { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { trackLength } from '../../shared/trackLength'
import { type EditorTrack, getEditorTrack, getSilence, previewUndo, saveTrim, type UndoPreview, undoEdit } from './api'
import {
  audition,
  type Boxes,
  boxWindow,
  centredBoxes,
  type CloseUpWindow,
  type Cut,
  type CutField,
  dragCutPoint,
  dragFade,
  isChanged,
  moveBox,
  trimTo,
  typeField,
  wholeTrack,
} from './cut'
import { fetchPeaks, PEAKS_PER_SECOND } from './peaks'
import { formatFade, formatTime, parseFade, parseTime } from './time'
import { trackMeta } from './trackMeta'
import { previewUrl, usePreview } from './usePreview'
import { type Box, Waveform } from './Waveform'

/** The way back to the Library; with unsaved changes it says they'll be dropped (leaving still
 * asks first). */
function Back({ changed = false }: { changed?: boolean }) {
  return (
    <Link to="/library" className="text-sm text-muted underline hover:text-fg">
      {changed ? 'Back (discard changes)' : 'Back to the Library'}
    </Link>
  )
}

/** The Audio editor: opens one Library track (`?track=<id>`, from the track modal's "Send to
 * audio editor"). Without a track, or for one it can't open, it says why and links back. */
export default function AudioEditorPage() {
  const [params] = useSearchParams()
  const raw = params.get('track')
  const trackId = raw !== null && /^\d+$/.test(raw) ? Number(raw) : null
  if (trackId === null) {
    return (
      <Notice title="Audio Editor">
        To trim a track, open it in the <Link to="/library" className="underline hover:text-fg">Library</Link> and
        choose "Send to audio editor" in its track window.
      </Notice>
    )
  }
  return <TrackLoader key={trackId} trackId={trackId} />
}

function TrackLoader({ trackId }: { trackId: number }) {
  const [track, setTrack] = useState<EditorTrack | null>(null)
  const [error, setError] = useState<string | null>(null)
  // Trims saved (and undone) since the page opened: each remounts the editor on the new audio,
  // with fresh peaks and the cut back to the whole track.
  const [version, setVersion] = useState(0)
  const [trimmed, setTrimmed] = useState<TrimmedState | null>(null)

  const reload = async () => {
    try {
      setTrack(await getEditorTrack(trackId))
      setVersion((v) => v + 1)
    } catch (err) {
      setError(`Couldn't open this track again: ${errorDetail(err)}`)
    }
  }
  const save = async (cut: Cut) => {
    const done = await saveTrim(trackId, cut)
    setTrimmed({ entryId: done.entry_id, length: done.length ?? cut.end - cut.start, undone: false })
    await reload()
  }

  useEffect(() => {
    let live = true
    getEditorTrack(trackId)
      .then((t) => live && setTrack(t))
      .catch((err) => {
        if (!live) return
        setError(
          err instanceof ApiError && err.status === 404
            ? "This track isn't in the Library any more."
            : `Couldn't open this track: ${errorDetail(err)}`,
        )
      })
    return () => {
      live = false
    }
  }, [trackId])

  if (error !== null) {
    return (
      <Notice title="Audio Editor" alert>
        {error}
      </Notice>
    )
  }
  if (track === null) return <p className="text-muted">Opening the track…</p>
  if (!track.editable) {
    return (
      <Notice title={track.title ?? 'Audio Editor'} alert>
        This track can't be trimmed right now: {track.reason ?? 'it is busy'}.
      </Notice>
    )
  }
  return (
    <Editor
      key={version}
      track={track}
      version={version}
      onSave={save}
      notice={(changed) =>
        trimmed && (
          <TrimmedNotice
            trimmed={trimmed}
            changed={changed}
            onUndone={async () => {
              setTrimmed({ ...trimmed, undone: true })
              await reload()
            }}
          />
        )
      }
    />
  )
}

type TrimmedState = { entryId: number; length: number; undone: boolean }

/** After a save: "Trimmed: now m:ss long" with Undo (the same warnings as Recent edits' Undo)
 * and the way back to the Library. Undo reloads the editor, so with unsaved changes (`changed`)
 * it asks to discard them first. */
function TrimmedNotice({
  trimmed,
  changed,
  onUndone,
}: {
  trimmed: TrimmedState
  changed: boolean
  onUndone: () => Promise<void>
}) {
  const [busy, setBusy] = useState(false)
  const [discarding, setDiscarding] = useState(false)
  const [confirming, setConfirming] = useState<UndoPreview | null>(null)
  const [refusal, setRefusal] = useState<string | null>(null)

  async function run(confirm: string | null) {
    setBusy(true)
    setRefusal(null)
    try {
      await undoEdit(trimmed.entryId, confirm)
      setConfirming(null)
      await onUndone()
    } catch (err) {
      setConfirming(null)
      if (err instanceof ApiError && err.code === 'confirmation_needed') {
        setConfirming(await previewUndo(trimmed.entryId))
      } else {
        setRefusal(errorDetail(err))
      }
    } finally {
      setBusy(false)
    }
  }

  async function undo() {
    setDiscarding(false)
    setBusy(true)
    setRefusal(null)
    let shown: UndoPreview
    try {
      shown = await previewUndo(trimmed.entryId)
    } catch (err) {
      setRefusal(errorDetail(err))
      setBusy(false)
      return
    }
    setBusy(false)
    if (shown.blocked.length) setRefusal(shown.blocked[0])
    else if (shown.verdict === 'unchanged') await run(null)
    else setConfirming(shown)
  }

  return (
    <div role="status" className="space-y-2 rounded border border-success/60 bg-success/10 px-4 py-3 text-sm">
      <div className="flex flex-wrap items-center gap-3">
        <p className="mr-auto font-semibold text-fg">
          {trimmed.undone ? 'Trim undone.' : `Trimmed: now ${trackLength(trimmed.length)} long`}
        </p>
        {!trimmed.undone && (
          <button
            type="button"
            disabled={busy || discarding}
            onClick={changed ? () => setDiscarding(true) : undo}
            className={`${BUTTON_SECONDARY} px-3 py-1.5 text-sm`}
          >
            {busy ? 'Undoing…' : 'Undo'}
          </button>
        )}
        <Back changed={changed} />
      </div>
      {discarding && (
        <div role="alert" className="flex flex-wrap items-center gap-3 rounded border border-warning/60 bg-warning/10 p-2">
          <p className="mr-auto">Discard your changes?</p>
          <button type="button" onClick={undo} className={`${BUTTON_PRIMARY} px-3 py-1.5 text-sm`}>
            Discard
          </button>
          <button
            type="button"
            onClick={() => setDiscarding(false)}
            className={`${BUTTON_SECONDARY} px-3 py-1.5 text-sm`}
          >
            Keep editing
          </button>
        </div>
      )}
      {refusal !== null && <p className="text-danger">{refusal}</p>}
      {confirming && (
        <div role="alert" className="space-y-2 rounded border border-warning/60 bg-warning/10 p-2">
          {confirming.messages.map((m) => (
            <p key={m}>{m}</p>
          ))}
          <div className="flex gap-2">
            <button type="button" disabled={busy} onClick={() => run(confirming.confirm)} className={BUTTON_PRIMARY}>
              Undo anyway
            </button>
            <button type="button" onClick={() => setConfirming(null)} className={BUTTON_SECONDARY}>
              Keep it
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

function Notice({ title, alert = false, children }: { title: string; alert?: boolean; children: React.ReactNode }) {
  return (
    <section className="max-w-xl">
      <h1 className="mb-2 text-2xl font-bold break-words text-fg">{title}</h1>
      <p role={alert ? 'alert' : undefined} className="mb-4 text-sm text-muted">
        {children}
      </p>
      <Back />
    </section>
  )
}

function Editor({
  track,
  version,
  onSave,
  notice,
}: {
  track: EditorTrack
  /** Trims saved since the page opened (the preview URL changes with it). */
  version: number
  /** Saves the Trim; throws when it couldn't, leaving the editor as it was. */
  onSave: (cut: Cut) => Promise<void>
  /** Shown under the header, told whether the cut has unsaved changes. */
  notice: (changed: boolean) => React.ReactNode
}) {
  const [peaks, setPeaks] = useState<Int8Array | null>(null)
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [peaksError, setPeaksError] = useState<string | null>(null)

  useEffect(() => {
    const abort = new AbortController()
    fetchPeaks(track.id, abort.signal)
      .then(setPeaks)
      .catch((err) => {
        if (!abort.signal.aborted) setPeaksError(errorDetail(err))
      })
    return () => abort.abort()
  }, [track.id])

  const length = track.length ?? (peaks ? peaks.length / 2 / PEAKS_PER_SECOND : 0)

  // The cut and where the close-ups look; null = the whole track, with the boxes centred on its
  // ends (as opened). The boxes move only when dragged, when `recentre` sets a new cut, or when a
  // typed or nudged cut point lands outside its close-up (`typeIn` re-centres that one).
  const [edited, setEdited] = useState<Cut | null>(null)
  const [placedBoxes, setPlacedBoxes] = useState<Boxes | null>(null)
  const cut = useMemo(() => edited ?? wholeTrack(length), [edited, length])
  const boxes = placedBoxes ?? centredBoxes(wholeTrack(length), length)
  const changed = isChanged(cut, length)
  const preview = usePreview(cut)
  const leaving = useLeaveWarning(changed)

  /** A new cut with both close-ups centred on it: Reset (null: the whole track), and later Trim
   * silence and Save. */
  const recentre = (next: Cut | null) => {
    setEdited(next)
    setPlacedBoxes(next && centredBoxes(next, length))
  }
  const moveTo = (edge: 'start' | 'end') => (left: number) => {
    const moved = moveBox(cut, boxes, edge, left, length)
    setEdited(moved.cut)
    setPlacedBoxes(moved.boxes)
  }
  const typeIn = (field: CutField, value: number) => {
    const typed = typeField(cut, boxes, field, value, length)
    setEdited(typed.cut)
    setPlacedBoxes(typed.boxes)
  }

  // Trim silence: asks where the audio begins and ends, and suggests that cut (saves nothing).
  // Its note shows until the cut changes again (`for` is the cut it was written about).
  const [findingSilence, setFindingSilence] = useState(false)
  const [silenceNote, setSilenceNote] = useState<{ text: string; error: boolean; for: Cut | null } | null>(null)
  const trimSilence = async () => {
    setFindingSilence(true)
    try {
      const { start, end } = await getSilence(track.id)
      const next = trimTo(cut, start, end, length)
      recentre(next)
      const none = start <= 0 && end >= length
      setSilenceNote(none ? { text: 'No silence at either end.', error: false, for: next } : null)
    } catch (err) {
      setSilenceNote({ text: `Couldn't find the silence: ${errorDetail(err)}`, error: true, for: edited })
    } finally {
      setFindingSilence(false)
    }
  }
  const note = silenceNote && silenceNote.for === edited ? silenceNote : null

  const save = async () => {
    preview.audioRef.current?.pause()
    setSaving(true)
    setSaveError(null)
    try {
      await onSave(cut) // on success the editor is remounted on the trimmed track
    } catch (err) {
      setSaveError(`Couldn't save the Trim: ${errorDetail(err)}`)
      setSaving(false)
    }
  }
  const overviewBoxes: Box[] = [
    { ...boxWindow(boxes, 'start', length), label: 'Start close-up', onMove: moveTo('start') },
    { ...boxWindow(boxes, 'end', length), label: 'End close-up', onMove: moveTo('end') },
  ]

  return (
    <section className="space-y-4">
      <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold break-words text-fg">{track.title ?? 'Untitled track'}</h1>
          <p className="text-sm break-words text-muted">
            {track.artist && <span className="text-fg">{track.artist}</span>}
            {track.artist && ' · '}
            {trackMeta(track)}
          </p>
        </div>
        <Back changed={changed} />
      </header>
      {notice(changed)}
      {/* The page's only player: the preview stream through a Web Audio gain node. */}
      <audio ref={preview.audioRef} src={previewUrl(track.id, version)} preload="metadata" />
      <div className="space-y-2">
        {peaksError !== null ? (
          <p role="alert" className="text-sm text-danger">
            {peaksError}
          </p>
        ) : peaks === null ? (
          <div style={{ height: 96 }} className="grid place-items-center rounded border border-line bg-raised text-sm text-muted">
            Drawing the waveform…
          </div>
        ) : (
          <Waveform
            peaks={peaks}
            from={0}
            to={length}
            height={96}
            label="Waveform of the whole track"
            cut={cut}
            boxes={overviewBoxes}
            playhead={preview.time}
            onSeek={preview.seek}
          />
        )}
        <div className="flex items-center gap-3">
          <button
            type="button"
            className={`${BUTTON_SECONDARY} w-20 py-1.5 text-sm`}
            onClick={preview.toggle}
            aria-label={preview.playing ? 'Pause' : 'Play'}
          >
            {preview.playing ? '❚❚ Pause' : '▶ Play'}
          </button>
          <span className="text-sm text-muted tabular-nums">
            {formatTime(preview.time)} / {trackLength(length)}
          </span>
          <span className="ml-auto hidden text-xs text-muted sm:inline">
            Drag a box to move its cut point and close-up; fine-tune and fade in the close-ups.
          </span>
        </div>
      </div>
      {length > 0 && (
        <div className="grid gap-4 md:grid-cols-2">
          {(['start', 'end'] as const).map((edge) => (
            <EdgePanel
              key={edge}
              edge={edge}
              peaks={peaks}
              length={length}
              cut={cut}
              view={boxWindow(boxes, edge, length)}
              onChange={setEdited}
              onType={typeIn}
              playhead={preview.time}
              onSeek={preview.seek}
              onPlay={() => {
                const { from, until } = audition(cut, edge)
                preview.playRange(from, until)
              }}
            />
          ))}
        </div>
      )}
      {/* Sticks to the bottom of the content column (not the window), so it never covers the side
          rail; on phones it sits above the bottom navigation. */}
      <div className="sticky bottom-[calc(4.5rem+env(safe-area-inset-bottom))] z-10 rounded border border-line bg-raised/95 px-4 py-3 shadow-lg backdrop-blur md:bottom-4">
        {leaving ? (
          <div role="alert" className="flex flex-wrap items-center gap-3 text-sm">
            <p className="mr-auto">Discard your changes?</p>
            <button type="button" className={`${BUTTON_PRIMARY} px-3 py-1.5 text-sm`} onClick={leaving.discard}>
              Discard
            </button>
            <button type="button" className={`${BUTTON_SECONDARY} px-3 py-1.5 text-sm`} onClick={leaving.stay}>
              Keep editing
            </button>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-sm text-muted tabular-nums">
              {formatTime(length)} → <span className="font-semibold text-fg">{formatTime(cut.end - cut.start)}</span>
            </span>
            {note && (
              <span role={note.error ? 'alert' : 'status'} className={`text-sm ${note.error ? 'text-danger' : 'text-muted'}`}>
                {note.text}
              </span>
            )}
            <span className="ml-auto flex flex-wrap items-center gap-3">
              <button
                type="button"
                className={`${BUTTON_SECONDARY} px-3 py-1.5 text-sm`}
                onClick={trimSilence}
                disabled={findingSilence || saving || length <= 0}
              >
                {findingSilence ? 'Finding silence…' : 'Trim silence'}
              </button>
              {changed && (
                <button
                  type="button"
                  className={`${BUTTON_SECONDARY} px-3 py-1.5 text-sm`}
                  disabled={saving}
                  onClick={() => recentre(null)}
                >
                  Reset
                </button>
              )}
              <button
                type="button"
                className={`${BUTTON_PRIMARY} inline-flex items-center gap-2 px-3 py-1.5 text-sm`}
                disabled={!changed || saving}
                onClick={save}
              >
                {saving && (
                  <span
                    aria-hidden
                    className="inline-block size-3 animate-spin rounded-full border-2 border-line border-t-accent"
                  />
                )}
                {saving ? 'Saving…' : 'Save'}
              </button>
            </span>
          </div>
        )}
        {saveError !== null && (
          <p role="alert" className="mt-2 text-sm text-danger">
            {saveError}
          </p>
        )}
      </div>
    </section>
  )
}

/** Asks before the page is left with unsaved changes: in-app navigation waits on the returned
 * prompt (`discard` goes on, `stay` cancels); closing or reloading the tab gets the browser's
 * own question. Null while nothing is waiting. */
function useLeaveWarning(changed: boolean): { discard: () => void; stay: () => void } | null {
  const blocker = useBlocker(changed)
  useEffect(() => {
    if (!changed) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [changed])
  if (blocker.state !== 'blocked') return null
  return { discard: () => blocker.proceed(), stay: () => blocker.reset() }
}

const EDGE = {
  start: { title: 'Start', play: '▶ Play the start', closeUp: 'Close-up of the start', fade: 'fadeIn', fadeTitle: 'Fade in' },
  end: { title: 'End', play: '▶ Play the end', closeUp: 'Close-up of the end', fade: 'fadeOut', fadeTitle: 'Fade out' },
} as const

/** The Start or End panel: its audition button, the close-up of its box's window (where the cut
 * points and fade knobs drag, stopping at its edges), the cut point's field and its fade's. */
function EdgePanel({
  edge,
  peaks,
  length,
  cut,
  view,
  onChange,
  onType,
  playhead,
  onSeek,
  onPlay,
}: {
  edge: 'start' | 'end'
  peaks: Int8Array | null
  length: number
  cut: Cut
  view: CloseUpWindow
  onChange: (cut: Cut) => void
  onType: (field: CutField, value: number) => void
  playhead: number
  onSeek: (t: number) => void
  onPlay: () => void
}) {
  const text = EDGE[edge]
  return (
    <div className="min-w-0 space-y-3 rounded border border-line bg-raised p-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-lg font-semibold text-fg">{text.title}</h2>
        <button type="button" className={`${BUTTON_SECONDARY} px-3 py-1.5 text-sm`} onClick={onPlay}>
          {text.play}
        </button>
      </div>
      {peaks === null ? (
        <div style={{ height: 150 }} className="rounded border border-line bg-surface" />
      ) : (
        <Waveform
          peaks={peaks}
          from={view.from}
          to={view.to}
          height={150}
          label={text.closeUp}
          kind="close-up"
          cut={cut}
          onDragCut={(dragged, t) =>
            onChange(
              dragged === 'fadeIn' || dragged === 'fadeOut'
                ? dragFade(cut, dragged, t, view, length)
                : dragCutPoint(cut, dragged, t, view, length),
            )
          }
          playhead={playhead}
          onSeek={onSeek}
        />
      )}
      <TimeField
        label={text.title}
        value={cut[edge]}
        onChange={(v) => onType(edge, v)}
      />
      <TimeField
        label={text.fadeTitle}
        value={cut[text.fade]}
        onChange={(v) => onType(text.fade, v)}
        format={formatFade}
        parse={parseFade}
      />
    </div>
  )
}

/** A cut point typed as m:ss.cc (or a fade's length in seconds, with `format`/`parse`), with −/+
 * nudges of 0.1 s; the cut rules keep it in bounds. A value that isn't a time goes back to the
 * current one. */
function TimeField({
  label,
  value,
  onChange,
  format = formatTime,
  parse = parseTime,
}: {
  label: string
  value: number
  onChange: (v: number) => void
  format?: (v: number) => string
  parse?: (text: string) => number | null
}) {
  const shown = format(value)
  const id = `cut-${label.toLowerCase().replace(/\s+/g, '-')}`
  const [text, setText] = useState<string | null>(null)
  const commit = () => {
    const v = text === null ? null : parse(text)
    if (v !== null) onChange(v)
    setText(null)
  }
  const nudge = 'rounded border border-line px-2 py-0.5 text-sm text-muted hover:bg-fg/5 hover:text-fg'
  return (
    <div className="flex items-center justify-between gap-2">
      <label htmlFor={id} className="text-sm text-muted">
        {label}
      </label>
      <span className="flex items-center gap-1">
        <button type="button" className={nudge} onClick={() => onChange(value - 0.1)} aria-label={`${label} −0.1 s`}>
          −
        </button>
        <input
          id={id}
          className={`${INPUT} w-24 text-center font-mono tabular-nums`}
          value={text ?? shown}
          onChange={(e) => setText(e.target.value)}
          onBlur={commit}
          onKeyDown={(e) => e.key === 'Enter' && commit()}
        />
        <button type="button" className={nudge} onClick={() => onChange(value + 0.1)} aria-label={`${label} +0.1 s`}>
          +
        </button>
      </span>
    </div>
  )
}
