import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { BUTTON_SECONDARY } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { FloatingPlayer } from '../../shared/FloatingPlayer'
import {
  deletePlaylist,
  downloadTracks,
  getPlaylist,
  markOpened,
  trackAudioUrl,
  type PlaylistPage as Page,
  type PlaylistTrack,
} from './api'
import { ConfirmDelete } from './ConfirmDelete'
import { deletePlaylistQuestion, playlistTitle, trackCounts } from './labels'
import { Mosaic } from './Mosaic'
import { previewSource } from './previewSource'
import { DownloadBar, PickTools, TrackTable, useTrackPicks, useTrackPreview, type TrackRow } from './TrackRows'

/**
 * A Playlist's own page (`/discovery/playlists/:id`): its header, then its tracks with the ones
 * the Library has marked "In Library". Opening it clears the card's "New" mark. Once something
 * fulfils Download requests, tracks can be ticked and downloaded from a sticky bar.
 */
export default function PlaylistPage() {
  const id = Number(useParams().id)
  const [page, setPage] = useState<Page | null>(null)
  const [error, setError] = useState<string | null>(null)
  const rows = page === null ? [] : page.tracks.map(playlistRow)
  const preview = useTrackPreview()
  // Ticks belong to one Playlist: opening another starts with none.
  const picks = useTrackPicks(page === null ? null : `playlist-${page.id}`, rows, async (keys) => {
    if (page !== null) setPage(await downloadTracks(page.id, keys.map(Number)))
  })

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
          {page.downloads_available && rows.length > 0 && <PickTools rows={rows} picks={picks} />}
          <TrackTable
            rows={rows}
            preview={preview}
            picks={page.downloads_available ? picks : null}
            empty="This playlist has no tracks."
          />
          {page.downloads_available && picks.picked.size > 0 && <DownloadBar picks={picks} />}
        </>
      )}
      {preview.player && <FloatingPlayer track={preview.player} onClose={preview.close} />}
    </section>
  )
}

/** A Playlist track as a track row, keyed by its Playlist track id; its Deezer clip is looked up
 * by that id (the server searches Deezer by artist + title). */
function playlistRow(track: PlaylistTrack): TrackRow {
  return {
    key: String(track.id),
    title: track.title,
    artist: track.artist,
    album: track.album,
    duration: track.duration,
    cover: track.cover,
    library_track_id: track.library_track_id,
    library_format: track.library_format,
    request: track.request,
    preview: previewSource(track, trackAudioUrl(track.id), { kind: 'playlist-track', id: track.id }),
  }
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
