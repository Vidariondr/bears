import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { ApiError } from '../../shared/api'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from '../../shared/controls'
import { CoverArt } from '../../shared/CoverArt'
import { errorDetail } from '../../shared/errorDetail'
import { FloatingPlayer, type PreviewTrack } from '../../shared/FloatingPlayer'
import { trackLength } from '../../shared/trackLength'
import {
  deletePlaylist,
  downloadTracks,
  findPreview,
  getPlaylist,
  markOpened,
  trackAudioUrl,
  type PlaylistPage as Page,
  type PlaylistTrack,
  type RequestState,
} from './api'
import { ConfirmDelete } from './ConfirmDelete'
import { deletePlaylistQuestion, playlistTitle, trackCounts } from './labels'
import { Mosaic } from './Mosaic'
import { downloadButtonLabel, pickable, requestLabel } from './picks'

/**
 * A Playlist's own page (`/discovery/playlists/:id`): its header, then its tracks with the ones
 * the Library has marked "In Library". Opening it clears the card's "New" mark. Once something
 * fulfils Download requests, tracks can be ticked and downloaded from a sticky bar.
 */
export default function PlaylistPage() {
  const id = Number(useParams().id)
  const [page, setPage] = useState<Page | null>(null)
  const [error, setError] = useState<string | null>(null)
  const preview = usePreview()
  const picks = usePicks(page, setPage)

  useEffect(() => {
    let current = true
    setPage(null)
    setError(null)
    getPlaylist(id)
      .then((loaded) => {
        if (!current) return
        setPage(loaded)
        // Best effort: a failure here only leaves the "New" mark for next time.
        if (loaded.new) markOpened(id).catch(() => {})
      })
      .catch((err) => current && setError(errorDetail(err)))
    return () => {
      current = false
    }
  }, [id])

  return (
    <section className={preview.player ? 'pb-36 md:pb-28' : ''}>
      <Link to="/discovery" className="mb-4 inline-block text-sm text-muted hover:text-fg">
        ← Discovery
      </Link>
      {page === null ? (
        error === null ? (
          <p className="text-muted">Loading playlist…</p>
        ) : (
          <>
            <h1 className="mb-2 text-2xl font-bold text-fg">Playlist</h1>
            <p role="alert" className="text-sm text-danger">
              Couldn't load this playlist: {error}
            </p>
          </>
        )
      ) : (
        <>
          <PlaylistHeader page={page} />
          {page.downloads_available && page.tracks.length > 0 && <PickTools tracks={page.tracks} picks={picks} />}
          <TrackTable tracks={page.tracks} preview={preview} picks={page.downloads_available ? picks : null} />
          {page.downloads_available && picks.picked.size > 0 && <DownloadBar picks={picks} />}
        </>
      )}
      {preview.player && <FloatingPlayer track={preview.player} onClose={preview.close} />}
    </section>
  )
}

type Picks = ReturnType<typeof usePicks>

/**
 * The ticks on the open Playlist page (they live on the page only) and the Download that turns
 * them into one Download request each, then clears them.
 */
function usePicks(page: Page | null, setPage: (page: Page) => void) {
  // Ticks belong to one Playlist: opening another starts with none.
  const [ticks, setTicks] = useState<{ playlistId: number; ids: ReadonlySet<number> } | null>(null)
  const [downloading, setDownloading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const picked: ReadonlySet<number> = page !== null && ticks?.playlistId === page.id ? ticks.ids : new Set()

  function set(ids: ReadonlySet<number>) {
    if (page !== null) setTicks({ playlistId: page.id, ids })
    setError(null)
  }

  function toggle(trackId: number) {
    const next = new Set(picked)
    if (!next.delete(trackId)) next.add(trackId)
    set(next)
  }

  function tickAll() {
    if (page !== null) set(new Set(page.tracks.filter(pickable).map((t) => t.id)))
  }

  async function download() {
    if (page === null) return
    setDownloading(true)
    setError(null)
    try {
      const updated = await downloadTracks(page.id, [...picked])
      setPage(updated)
      setTicks(null)
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setDownloading(false)
    }
  }

  return { picked, downloading, error, toggle, tickAll, clear: () => set(new Set()), download }
}

/** "Tick all not in Library", and "Clear" while something is ticked. */
function PickTools({ tracks, picks }: { tracks: PlaylistTrack[]; picks: Picks }) {
  return (
    <div className="mb-2 flex items-center gap-2">
      <button type="button" className={BUTTON_SECONDARY} disabled={!tracks.some(pickable)} onClick={picks.tickAll}>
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
function DownloadBar({ picks }: { picks: Picks }) {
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

type Preview = ReturnType<typeof usePreview>

/**
 * The page's one preview player. An In Library track plays its Library file; any other track
 * plays Deezer's 30-second clip, looked up on each press (Deezer's URLs expire). A track Deezer
 * has nothing for is remembered for the rest of the page's life ("No preview found").
 */
function usePreview() {
  const [player, setPlayer] = useState<PreviewTrack | null>(null)
  const [playingId, setPlayingId] = useState<number | null>(null)
  const [lookingUp, setLookingUp] = useState<number | null>(null)
  const [noPreview, setNoPreview] = useState<ReadonlySet<number>>(new Set())
  const [failed, setFailed] = useState<ReadonlyMap<number, string>>(new Map())
  // The latest press: a slow lookup answering after another press doesn't take the player.
  const latest = useRef(0)

  function play(track: PlaylistTrack) {
    const press = ++latest.current
    setFailed((prev) => without(prev, track.id))
    if (track.library_track_id !== null) {
      setLookingUp(null)
      setPlayingId(track.id)
      setPlayer({
        key: `library-${track.id}`,
        src: trackAudioUrl(track.id),
        fileName: 'library-file',
        title: track.title,
        artist: track.artist,
      })
      return
    }
    setLookingUp(track.id)
    findPreview(track.id)
      .then((url) => {
        if (press !== latest.current) return
        setPlayingId(track.id)
        setPlayer({
          key: `deezer-${track.id}`,
          src: url,
          fileName: 'preview.mp3',
          title: track.title,
          artist: `${track.artist}  ·  30-second preview`,
        })
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 404) {
          setNoPreview((prev) => new Set(prev).add(track.id))
        } else {
          setFailed((prev) => new Map(prev).set(track.id, errorDetail(err)))
        }
      })
      .finally(() => press === latest.current && setLookingUp(null))
  }

  function close() {
    latest.current++
    setLookingUp(null)
    setPlayer(null)
    setPlayingId(null)
  }

  return { player, playingId, lookingUp, noPreview, failed, play, close }
}

function without<K, V>(map: ReadonlyMap<K, V>, key: K): ReadonlyMap<K, V> {
  if (!map.has(key)) return map
  const next = new Map(map)
  next.delete(key)
  return next
}

/** The mosaic, series, date title and counts, and "Delete playlist" (back to the home after). */
function PlaylistHeader({ page }: { page: Page }) {
  const navigate = useNavigate()
  const [confirming, setConfirming] = useState(false)
  const title = playlistTitle(page, page.date)

  async function handleDelete() {
    await deletePlaylist(page.id)
    void navigate('/discovery')
  }

  return (
    <header className="mb-6 flex flex-wrap items-end gap-5">
      <Mosaic covers={page.covers} className="size-40" />
      <div className="min-w-0">
        <p className="text-xs font-semibold tracking-wide text-muted uppercase">{page.name}</p>
        <h1 className="text-2xl font-bold break-words text-fg">{title}</h1>
        <p className="mt-1 text-sm text-muted">{trackCounts(page.track_count, page.in_library)}</p>
      </div>
      <button type="button" aria-haspopup="dialog" className={`${BUTTON_SECONDARY} ml-auto`} onClick={() => setConfirming(true)}>
        Delete playlist
      </button>
      <ConfirmDelete
        question={confirming ? deletePlaylistQuestion(title) : null}
        onDelete={handleDelete}
        onCancel={() => setConfirming(false)}
      />
    </header>
  )
}

function TrackTable({
  tracks,
  preview,
  picks,
}: {
  tracks: PlaylistTrack[]
  preview: Preview
  /** null: nothing fulfils Download requests, so there are no checkboxes. */
  picks: Picks | null
}) {
  if (tracks.length === 0) return <p className="text-sm text-muted">This playlist has no tracks.</p>
  return (
    <table className="w-full text-sm">
      <thead className="sr-only">
        <tr>
          {picks && <th>Pick</th>}
          <th>Play</th>
          <th>Title</th>
          <th>Artist</th>
          <th>Album</th>
          <th>Length</th>
          <th>State</th>
        </tr>
      </thead>
      <tbody>
        {tracks.map((track) => (
          <TrackRow key={track.id} track={track} preview={preview} picks={picks} />
        ))}
      </tbody>
    </table>
  )
}

function TrackRow({ track, preview, picks }: { track: PlaylistTrack; preview: Preview; picks: Picks | null }) {
  const inLibrary = track.library_track_id !== null
  const ticked = picks?.picked.has(track.id) ?? false
  return (
    <tr className={`border-b border-line/60 ${inLibrary ? 'text-muted' : ''} ${ticked ? 'bg-accent/10' : ''}`}>
      {picks && (
        <td className="w-7 py-1.5 pr-1">
          <input
            type="checkbox"
            aria-label={`Pick ${track.title}`}
            className="size-4 accent-accent"
            checked={ticked}
            disabled={!pickable(track) || picks.downloading}
            onChange={() => picks.toggle(track.id)}
          />
        </td>
      )}
      <td className="w-9 py-1.5 pr-2">
        <PlayCell track={track} preview={preview} />
      </td>
      <td className="py-1.5 pr-3">
        <div className="flex min-w-0 items-center gap-2">
          <CoverArt url={track.cover} size="sm" />
          <div className="min-w-0">
            <div className="font-medium break-words text-fg">{track.title}</div>
            {/* The artist column is hidden on a phone; it goes under the title instead. */}
            <div className="text-xs break-words text-muted md:hidden">{track.artist}</div>
          </div>
        </div>
      </td>
      <td className="hidden py-1.5 pr-3 break-words md:table-cell">{track.artist}</td>
      <td className="hidden py-1.5 pr-3 break-words text-muted md:table-cell">{track.album}</td>
      <td className="py-1.5 pr-3 text-right text-muted tabular-nums">{trackLength(track.duration)}</td>
      <td className="w-28 py-1.5 text-xs">
        {inLibrary ? (
          <span className="rounded border border-line px-1.5 py-0.5 whitespace-nowrap text-muted">In Library</span>
        ) : (
          track.request && <RequestStatus state={track.request} />
        )}
      </td>
    </tr>
  )
}

/** A track's Download request: requested, in the importer (a link there), or failed. */
function RequestStatus({ state }: { state: RequestState }) {
  const label = requestLabel(state.status)
  const pill = 'inline-flex items-center rounded-full border px-2 py-px text-[0.6875rem] whitespace-nowrap'
  if (state.status === 'arrived') {
    return (
      <Link to="/importer" className={`${pill} border-accent/60 text-fg hover:bg-fg/5`}>
        {label} →
      </Link>
    )
  }
  if (state.status === 'failed') {
    return (
      <span title={state.error ?? undefined} className={`${pill} border-danger/60 text-danger`}>
        {label}
      </span>
    )
  }
  return <span className={`${pill} border-line text-muted`}>{label}</span>
}

/** ▶ for the track, or a dash once Deezer turned out to have no preview of it. */
function PlayCell({ track, preview }: { track: PlaylistTrack; preview: Preview }) {
  if (preview.noPreview.has(track.id)) {
    return (
      <span title="No preview found" className="flex size-7 items-center justify-center text-muted/50">
        <span aria-hidden="true">–</span>
        <span className="sr-only">No preview found</span>
      </span>
    )
  }
  const playing = preview.playingId === track.id
  const lookingUp = preview.lookingUp === track.id
  const failed = preview.failed.get(track.id)
  return (
    <button
      type="button"
      aria-label={`Play ${track.title}`}
      title={failed ? `Couldn't find a preview: ${failed}` : lookingUp ? 'Finding a preview…' : 'Play'}
      aria-pressed={playing}
      aria-busy={lookingUp}
      disabled={lookingUp}
      onClick={() => preview.play(track)}
      className={`flex size-7 items-center justify-center rounded-full text-xs hover:bg-fg/10 disabled:cursor-wait disabled:opacity-50 ${
        playing ? 'text-accent' : failed ? 'text-danger' : 'text-muted hover:text-fg'
      }`}
    >
      ▶
    </button>
  )
}
