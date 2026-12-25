import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router'
import { BearMark } from '../../shared/BearMark'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { deleteOpened, deletePlaylist, getRows, type HomeRows, type PlaylistCard as Card, refresh, type SeriesRow } from './api'
import { ConfirmDelete } from './ConfirmDelete'
import { EditRowsPanel } from './EditRowsPanel'
import { deleteOpenedQuestion, deletePlaylistQuestion, playlistTitle } from './labels'
import { PlaylistCard } from './PlaylistCard'
import { AlbumPage } from './AlbumPage'
import { ArtistPage } from './ArtistPage'
import { SearchBox, SearchResults } from './Search'
import { searchAlbumId, searchArtistId, searchQuery } from './searchUrl'

/** What the open delete confirm is about: one Playlist, or a row's opened ones. */
type PendingDelete = { playlist: Card; row: SeriesRow } | { opened: SeriesRow }

// How often the home asks again while a check of ListenBrainz runs.
const CHECKING_POLL_MS = 1500

/** Discovery's home: the Search box, then one row of Playlist cards per series ("Shelves"),
 * or a Search page in their place: results (`/discovery/search?q=…`), an artist
 * (`/discovery/artist/{deezerId}?q=…`) or an album (`/discovery/album/{deezerId}?q=…`). */
export default function DiscoveryPage() {
  const location = useLocation()
  const query = searchQuery(location.pathname, location.search)
  const albumId = searchAlbumId(location.pathname)
  const artistId = searchArtistId(location.pathname)
  const searching = query !== '' || albumId !== null || artistId !== null
  // The Search page shown in place of the shelves (a sibling of the box: keys differ from its).
  const searchPage =
    albumId !== null ? (
      <AlbumPage key={`album-${albumId}`} albumId={albumId} query={query} />
    ) : artistId !== null ? (
      <ArtistPage key={`artist-${artistId}`} artistId={artistId} query={query} />
    ) : query ? (
      <SearchResults key={`results-${query}`} query={query} />
    ) : null
  const [home, setHome] = useState<HomeRows | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [refreshError, setRefreshError] = useState<string | null>(null)
  const [editingRows, setEditingRows] = useState(false)
  const [pendingDelete, setPendingDelete] = useState<PendingDelete | null>(null)

  const load = useCallback(async () => {
    try {
      setHome(await getRows())
      setLoadError(null)
    } catch (err) {
      setLoadError(errorDetail(err))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const checking = home?.checking ?? false
  // No polling under a Search page, which hides the shelves; it resumes on the way back.
  useEffect(() => {
    if (!checking || searching) return
    const timer = window.setTimeout(() => void load(), CHECKING_POLL_MS)
    return () => window.clearTimeout(timer)
  }, [checking, searching, home, load])

  async function handleRefresh() {
    setRefreshError(null)
    try {
      await refresh()
    } catch (err) {
      setRefreshError(errorDetail(err))
    }
    await load()
  }

  async function handleDelete() {
    if (pendingDelete === null) return
    if ('opened' in pendingDelete) {
      setHome(await deleteOpened(pendingDelete.opened.series))
    } else {
      await deletePlaylist(pendingDelete.playlist.id)
      await load()
    }
    setPendingDelete(null)
  }

  const question =
    pendingDelete === null
      ? null
      : 'opened' in pendingDelete
        ? deleteOpenedQuestion(openedIn(pendingDelete.opened).length, pendingDelete.opened.name)
        : deletePlaylistQuestion(playlistTitle(pendingDelete.row, pendingDelete.playlist.date))

  if (home !== null && home.username === '') {
    return (
      <section>
        <h1 className="mb-6 text-2xl font-bold text-fg">Discovery</h1>
        <SearchBox key={`box-${query}`} query={query} />
        {searchPage ?? <EmptyState />}
      </section>
    )
  }

  return (
    <section>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-fg">Discovery</h1>
        <div className={`flex items-center gap-2 ${searching ? 'hidden' : ''}`}>
          {checking && (
            <span role="status" className="text-xs text-muted">
              Checking ListenBrainz…
            </span>
          )}
          <button type="button" className={BUTTON_SECONDARY} disabled={checking || home === null} onClick={() => void handleRefresh()}>
            Refresh
          </button>
          <button
            type="button"
            className={BUTTON_SECONDARY}
            aria-expanded={editingRows}
            disabled={home === null}
            onClick={() => setEditingRows((open) => !open)}
          >
            Edit rows
          </button>
        </div>
      </div>

      <SearchBox key={`box-${query}`} query={query} />

      {searchPage ?? (
        <>
          {editingRows && home !== null && (
            <EditRowsPanel layout={home.layout} onSaved={setHome} onDone={() => setEditingRows(false)} />
          )}

          {(home?.notice || refreshError || loadError) && (
            <p role="alert" className="mb-4 rounded border border-warning/50 bg-warning/10 px-3 py-2 text-sm break-words text-fg">
              {loadError !== null
                ? `Couldn't load your playlists: ${loadError}`
                : refreshError !== null
                  ? `Couldn't start a check: ${refreshError}`
                  : home?.notice}
            </p>
          )}

          {home === null ? (
            loadError === null && <p className="text-muted">Loading playlists…</p>
          ) : (
            <div className="flex flex-col gap-8">
              {home.rows.map((row) => (
                <section key={row.series} aria-labelledby={`series-${row.series}`}>
                  <div className="mb-2 flex items-baseline justify-between gap-3">
                    <div className="min-w-0">
                      <h2 id={`series-${row.series}`} className="text-lg font-semibold">
                        {row.name}
                      </h2>
                      <p className="text-xs text-muted">{row.blurb}</p>
                    </div>
                    {openedIn(row).length > 0 && (
                      <button
                        type="button"
                        aria-haspopup="dialog"
                        className="shrink-0 text-xs text-muted hover:text-fg"
                        onClick={() => setPendingDelete({ opened: row })}
                      >
                        Delete opened ({openedIn(row).length})
                      </button>
                    )}
                  </div>
                  {row.playlists.length === 0 ? (
                    <p className="text-sm text-muted">No playlists yet.</p>
                  ) : (
                    <ul className="-mx-1 flex gap-3 overflow-x-auto px-1 pb-2">
                      {row.playlists.map((playlist) => (
                        <PlaylistCard key={playlist.id} playlist={playlist} series={row}>
                          <button
                            type="button"
                            aria-haspopup="dialog"
                            aria-label={`Delete ${playlistTitle(row, playlist.date)}`}
                            title="Delete playlist"
                            className="absolute top-2 right-2 hidden size-6 items-center justify-center rounded-full bg-raised/90 text-xs text-muted shadow group-focus-within:flex group-hover:flex hover:text-danger"
                            onClick={() => setPendingDelete({ playlist, row })}
                          >
                            ✕
                          </button>
                        </PlaylistCard>
                      ))}
                    </ul>
                  )}
                </section>
              ))}
            </div>
          )}
        </>
      )}

      <ConfirmDelete question={question} onDelete={handleDelete} onCancel={() => setPendingDelete(null)} />
    </section>
  )
}

/** A row's Playlists the user has opened: what its "Delete opened" deletes. */
function openedIn(row: SeriesRow): Card[] {
  return row.playlists.filter((playlist) => !playlist.new)
}

/** No ListenBrainz username yet: where to set one, and how plays reach ListenBrainz. */
function EmptyState() {
  return (
    <div className="mx-auto mt-16 max-w-md rounded border border-line bg-raised p-6 text-center">
      <BearMark className="mx-auto mb-3 size-12" />
      <p className="font-semibold">Add your ListenBrainz username to see your playlists</p>
      <p className="mt-1 text-sm text-muted">
        ListenBrainz makes them from what you play. Turn on ListenBrainz scrobbling in Navidrome so your plays reach it.
      </p>
      <Link to="/settings" className={`${BUTTON_PRIMARY} mt-4 inline-block`}>
        Open Settings
      </Link>
    </div>
  )
}
