import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ApiError } from '../../shared/api'
import { BUTTON_SECONDARY } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { trackLength } from '../../shared/trackLength'
import { type EditorTrack, getEditorTrack } from './api'
import { fetchPeaks } from './peaks'
import { formatTime } from './time'
import { trackMeta } from './trackMeta'
import { previewUrl, usePreview } from './usePreview'
import { Waveform } from './Waveform'

const BACK = (
  <Link to="/library" className="text-sm text-muted underline hover:text-fg">
    Back to the Library
  </Link>
)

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
  return <Editor track={track} />
}

function Notice({ title, alert = false, children }: { title: string; alert?: boolean; children: React.ReactNode }) {
  return (
    <section className="max-w-xl">
      <h1 className="mb-2 text-2xl font-bold break-words text-fg">{title}</h1>
      <p role={alert ? 'alert' : undefined} className="mb-4 text-sm text-muted">
        {children}
      </p>
      {BACK}
    </section>
  )
}

function Editor({ track }: { track: EditorTrack }) {
  const [peaks, setPeaks] = useState<Int8Array | null>(null)
  const [peaksError, setPeaksError] = useState<string | null>(null)
  const preview = usePreview()

  useEffect(() => {
    const abort = new AbortController()
    fetchPeaks(track.id, abort.signal)
      .then(setPeaks)
      .catch((err) => {
        if (!abort.signal.aborted) setPeaksError(errorDetail(err))
      })
    return () => abort.abort()
  }, [track.id])

  const length = track.length ?? (peaks ? peaks.length / 2 / 100 : 0)

  return (
    <section>
      <header className="mb-4 flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold break-words text-fg">{track.title ?? 'Untitled track'}</h1>
          <p className="text-sm break-words text-muted">
            {track.artist && <span className="text-fg">{track.artist}</span>}
            {track.artist && ' · '}
            {trackMeta(track)}
          </p>
        </div>
        {BACK}
      </header>
      {/* The page's only player: the preview stream through a Web Audio gain node. */}
      <audio ref={preview.audioRef} src={previewUrl(track.id)} preload="metadata" />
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
        </div>
      </div>
    </section>
  )
}
