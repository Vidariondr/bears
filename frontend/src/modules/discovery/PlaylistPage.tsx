import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { BUTTON_SECONDARY } from '../../shared/controls'
import { CoverArt } from '../../shared/CoverArt'
import { errorDetail } from '../../shared/errorDetail'
import { trackLength } from '../../shared/trackLength'
import { deletePlaylist, getPlaylist, markOpened, type PlaylistPage as Page, type PlaylistTrack } from './api'
import { ConfirmDelete } from './ConfirmDelete'
import { deletePlaylistQuestion, playlistTitle, trackCounts } from './labels'
import { Mosaic } from './Mosaic'

/**
 * A Playlist's own page (`/discovery/playlists/:id`): its header, then its tracks with the ones
 * the Library has marked "In Library". Opening it clears the card's "New" mark.
 */
export default function PlaylistPage() {
  const id = Number(useParams().id)
  const [page, setPage] = useState<Page | null>(null)
  const [error, setError] = useState<string | null>(null)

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
    <section>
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
          <TrackTable tracks={page.tracks} />
        </>
      )}
    </section>
  )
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

function TrackTable({ tracks }: { tracks: PlaylistTrack[] }) {
  if (tracks.length === 0) return <p className="text-sm text-muted">This playlist has no tracks.</p>
  return (
    <table className="w-full text-sm">
      <thead className="sr-only">
        <tr>
          <th>Title</th>
          <th>Artist</th>
          <th>Album</th>
          <th>Length</th>
          <th>State</th>
        </tr>
      </thead>
      <tbody>
        {tracks.map((track) => (
          <TrackRow key={track.id} track={track} />
        ))}
      </tbody>
    </table>
  )
}

function TrackRow({ track }: { track: PlaylistTrack }) {
  const inLibrary = track.library_track_id !== null
  return (
    <tr className={`border-b border-line/60 ${inLibrary ? 'text-muted' : ''}`}>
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
      <td className="w-24 py-1.5 text-xs">
        {inLibrary && <span className="rounded border border-line px-1.5 py-0.5 whitespace-nowrap text-muted">In Library</span>}
      </td>
    </tr>
  )
}
