import { useRef, useState } from 'react'
import { Link } from 'react-router'
import { ApiError } from '../../shared/api'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from '../../shared/controls'
import { CoverArt } from '../../shared/CoverArt'
import { DownloadStatus } from '../../shared/DownloadStatus'
import { downloadStateLabel, type DownloadState } from '../../shared/downloadState'
import { errorDetail } from '../../shared/errorDetail'
import type { PreviewTrack } from '../../shared/FloatingPlayer'
import { useToast } from '../../shared/Toast'
import { trackLength } from '../../shared/trackLength'
import { findClip } from './api'
import { downloadButtonLabel, pickable, sameSongTaken, tickable } from './picks'
import type { PreviewSource } from './previewSource'

/**
 * One row of a Discovery track list (a Playlist's, or a Search page's), whatever the page got it
 * from. The `library_*` and `request` fields mean what they do on a Playlist track.
 */
export type TrackRow = {
  /** Unique in its list; what the ticks and the preview are keyed by. */
  key: string
  /** The song (the server's normalised artist + title: Search rows): a tick on one copy of a
   * song keeps the other copies on the page from being ticked. A Playlist row has none. */
  song?: string
  title: string
  artist: string
  album: string | null
  /** Seconds. */
  duration: number | null
  cover: string | null
  /** Shown in the number column (`columns.number`). */
  number?: number
  /** Links the artist and album names (Search rows); a Playlist row has none. */
  artistHref?: string
  albumHref?: string
  library_track_id: number | null
  library_format: string | null
  request: DownloadState | null
  /** What ▶ plays (`previewSource`). */
  preview: PreviewSource
}

/** Which optional columns a list shows. Cover, artist and album are on unless turned off; the
 * number column is off unless turned on. */
export type TrackColumns = { cover?: boolean; artist?: boolean; album?: boolean; number?: boolean }

export type TrackPicks = ReturnType<typeof useTrackPicks>

/**
 * The ticks on the open list (they live on the page only) and the Download that hands them to
 * `onDownload`, then clears them. `listKey` names the list shown: when the page shows another
 * one (another Playlist), it starts with no ticks. null: no list yet.
 */
export function useTrackPicks(listKey: string | null, rows: TrackRow[], onDownload: (keys: string[]) => Promise<void>) {
  const [ticks, setTicks] = useState<{ listKey: string; keys: ReadonlySet<string> } | null>(null)
  const [downloading, setDownloading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const picked: ReadonlySet<string> = listKey !== null && ticks?.listKey === listKey ? ticks.keys : new Set()
  // Rows whose song is ticked on another row (all the page's rows, shown or not).
  const taken = sameSongTaken(rows, picked)

  function set(keys: ReadonlySet<string>) {
    if (listKey !== null) setTicks({ listKey, keys })
    setError(null)
  }

  function toggle(key: string) {
    const next = new Set(picked)
    if (!next.delete(key)) next.add(key)
    set(next)
  }

  function tickAll() {
    set(new Set(tickable(rows).map((row) => row.key)))
  }

  async function download() {
    if (listKey === null) return
    setDownloading(true)
    setError(null)
    try {
      await onDownload([...picked])
      setTicks(null)
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setDownloading(false)
    }
  }

  return { picked, taken, downloading, error, toggle, tickAll, clear: () => set(new Set()), download }
}

/** "Tick all not in Library", and "Clear" while something is ticked. */
export function PickTools({ rows, picks }: { rows: TrackRow[]; picks: TrackPicks }) {
  return (
    <div className="mb-2 flex items-center gap-2">
      <button type="button" className={BUTTON_SECONDARY} disabled={!rows.some(pickable)} onClick={picks.tickAll}>
        Tick all not in Library
      </button>
      {picks.picked.size > 0 && (
        <button type="button" className={BUTTON_SECONDARY} onClick={picks.clear}>
          Clear
        </button>
      )}
    </div>
  )
}

/** The sticky bar: how many are ticked and "Download N tracks", which is the confirmation. */
export function DownloadBar({ picks }: { picks: TrackPicks }) {
  const count = picks.picked.size
  return (
    <div
      role="region"
      aria-label="Download picked tracks"
      className="sticky bottom-20 z-10 mt-3 flex flex-wrap items-center justify-between gap-2 rounded border border-line bg-raised p-3 shadow-lg md:bottom-4"
    >
      <span className="text-sm">{count} picked</span>
      {picks.error && (
        <span role="alert" className="text-sm text-danger">
          Couldn't download: {picks.error}
        </span>
      )}
      <button type="button" className={BUTTON_PRIMARY} disabled={picks.downloading} onClick={() => void picks.download()}>
        {downloadButtonLabel(count)}
      </button>
    </div>
  )
}

export type TrackPreview = ReturnType<typeof useTrackPreview>

/**
 * The page's one preview player: the page renders `player` in its one `FloatingPlayer`. A row
 * plays its `preview`: its Library file, or Deezer's 30-second clip looked up on each press
 * (Deezer's URLs expire). A failed lookup is toasted; a row Deezer has nothing for is
 * remembered for the rest of the page's life (`noPreviewLabel`).
 */
export function useTrackPreview() {
  const toast = useToast()
  const [player, setPlayer] = useState<PreviewTrack | null>(null)
  const [playingKey, setPlayingKey] = useState<string | null>(null)
  const [lookingUp, setLookingUp] = useState<string | null>(null)
  const [noPreview, setNoPreview] = useState<ReadonlySet<string>>(new Set())
  const [failed, setFailed] = useState<ReadonlyMap<string, string>>(new Map())
  // The latest press: a slow lookup answering after another press doesn't take the player.
  const latest = useRef(0)

  function play(row: TrackRow) {
    const press = ++latest.current
    const source = row.preview
    setFailed((prev) => without(prev, row.key))
    if (source.kind === 'library') {
      setLookingUp(null)
      setPlayingKey(row.key)
      setPlayer({
        key: `library-${row.key}`,
        src: source.src,
        fileName: `library.${source.format}`,
        title: row.title,
        artist: row.artist,
      })
      return
    }
    setLookingUp(row.key)
    findClip(source)
      .then((url) => {
        if (press !== latest.current) return
        setPlayingKey(row.key)
        setPlayer({
          key: `deezer-${row.key}`,
          src: url,
          fileName: 'preview.mp3',
          title: row.title,
          artist: `${row.artist}  ·  30-second preview`,
        })
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 404) {
          setNoPreview((prev) => new Set(prev).add(row.key))
          toast.show(noPreviewLabel(row))
        } else {
          const detail = errorDetail(err)
          setFailed((prev) => new Map(prev).set(row.key, detail))
          toast.show(`Couldn't find a preview for “${row.title}”: ${detail}`)
        }
      })
      .finally(() => press === latest.current && setLookingUp(null))
  }

  function close() {
    latest.current++
    setLookingUp(null)
    setPlayer(null)
    setPlayingKey(null)
  }

  return { player, playingKey, lookingUp, noPreview, failed, play, close }
}

function without<K, V>(map: ReadonlyMap<K, V>, key: K): ReadonlyMap<K, V> {
  if (!map.has(key)) return map
  const next = new Map(map)
  next.delete(key)
  return next
}

/** The rows as a table: ▶, title, artist, album, length and In Library / request state, with a
 * checkbox each when `picks` is given. */
export function TrackTable({
  rows,
  preview,
  picks,
  columns = {},
  empty,
}: {
  rows: TrackRow[]
  preview: TrackPreview
  /** null: nothing fulfils Download requests, so there are no checkboxes. */
  picks: TrackPicks | null
  columns?: TrackColumns
  /** Shown instead of an empty table. */
  empty: string
}) {
  if (rows.length === 0) return <p className="text-sm text-muted">{empty}</p>
  const shown = { cover: true, artist: true, album: true, number: false, ...columns }
  return (
    <table className="w-full text-sm">
      <thead className="sr-only">
        <tr>
          {picks && <th>Pick</th>}
          <th>Play</th>
          {shown.number && <th>Number</th>}
          <th>Title</th>
          {shown.artist && <th>Artist</th>}
          {shown.album && <th>Album</th>}
          <th>Length</th>
          <th>State</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <Row key={row.key} row={row} preview={preview} picks={picks} shown={shown} />
        ))}
      </tbody>
    </table>
  )
}

function Row({
  row,
  preview,
  picks,
  shown,
}: {
  row: TrackRow
  preview: TrackPreview
  picks: TrackPicks | null
  shown: Required<TrackColumns>
}) {
  const inLibrary = row.library_track_id !== null
  const ticked = picks?.picked.has(row.key) ?? false
  return (
    <tr className={`border-b border-line/60 ${inLibrary ? 'text-muted' : ''} ${ticked ? 'bg-accent/10' : ''}`}>
      {picks && (
        <td className="w-7 py-1.5 pr-1">
          <input
            type="checkbox"
            aria-label={`Pick ${row.title}`}
            className="size-4 accent-accent"
            checked={ticked}
            disabled={!pickable(row) || picks.taken.has(row.key) || picks.downloading}
            onChange={() => picks.toggle(row.key)}
          />
        </td>
      )}
      <td className="w-9 py-1.5 pr-2">
        <PlayCell row={row} preview={preview} />
      </td>
      {shown.number && <td className="w-6 py-1.5 pr-2 text-right text-xs text-muted tabular-nums">{row.number}</td>}
      <td className="py-1.5 pr-3">
        <div className="flex min-w-0 items-center gap-2">
          {shown.cover && <CoverArt url={row.cover} size="sm" />}
          <div className="min-w-0">
            <div className="font-medium break-words text-fg">{row.title}</div>
            {/* The artist column is hidden on a phone; it goes under the title instead. */}
            {shown.artist && (
              <div className="text-xs break-words text-muted md:hidden">
                <NameLink name={row.artist} href={row.artistHref} />
              </div>
            )}
          </div>
        </div>
      </td>
      {shown.artist && (
        <td className="hidden py-1.5 pr-3 break-words md:table-cell">
          <NameLink name={row.artist} href={row.artistHref} />
        </td>
      )}
      {shown.album && (
        <td className="hidden py-1.5 pr-3 break-words text-muted md:table-cell">
          <NameLink name={row.album} href={row.albumHref} />
        </td>
      )}
      <td className="py-1.5 pr-3 text-right text-muted tabular-nums">{trackLength(row.duration)}</td>
      <td className="w-28 py-1.5 text-xs">
        {inLibrary ? (
          <span className="rounded border border-line px-1.5 py-0.5 whitespace-nowrap text-muted">In Library</span>
        ) : (
          row.request && <DownloadStatus state={row.request} label={downloadStateLabel(row.request.status, 'Requested')} />
        )}
      </td>
    </tr>
  )
}

/** An artist or album name: a link to its page when the row has one, else plain text. */
function NameLink({ name, href }: { name: string | null; href?: string }) {
  if (href === undefined || name === null) return name
  return (
    <Link to={href} className="hover:text-fg hover:underline">
      {name}
    </Link>
  )
}

function noPreviewLabel(row: TrackRow) {
  return `No preview found for “${row.title}”`
}

/** ▶ for the row, muted and disabled once Deezer turned out to have no preview of it. */
function PlayCell({ row, preview }: { row: TrackRow; preview: TrackPreview }) {
  if (preview.noPreview.has(row.key)) {
    return (
      <button
        type="button"
        disabled
        aria-label={noPreviewLabel(row)}
        title={noPreviewLabel(row)}
        className="flex size-7 cursor-not-allowed items-center justify-center rounded-full text-xs text-muted opacity-40"
      >
        ▶
      </button>
    )
  }
  const playing = preview.playingKey === row.key
  const lookingUp = preview.lookingUp === row.key
  const failed = preview.failed.get(row.key)
  return (
    <button
      type="button"
      aria-label={`Play ${row.title}`}
      title={failed ? `Couldn't find a preview: ${failed}` : lookingUp ? 'Finding a preview…' : 'Play'}
      aria-pressed={playing}
      aria-busy={lookingUp}
      disabled={lookingUp}
      onClick={() => preview.play(row)}
      className={`flex size-7 items-center justify-center rounded-full text-xs hover:bg-fg/10 disabled:cursor-wait disabled:opacity-50 ${
        playing ? 'text-accent' : failed ? 'text-danger' : 'text-muted hover:text-fg'
      }`}
    >
      ▶
    </button>
  )
}
