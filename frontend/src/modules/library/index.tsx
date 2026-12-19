import { Fragment, useCallback, useEffect, useRef, useState } from 'react'
import { BUTTON_SECONDARY, INPUT } from '../../shared/controls'
import { CoverArt } from '../../shared/CoverArt'
import { FloatingPlayer, type PreviewTrack } from '../../shared/FloatingPlayer'
import { AlbumModal } from './AlbumModal'
import { AlbumTracks, type ReleaseCounts } from './AlbumTracks'
import {
  albumCoverUrl,
  trackAudioUrl,
  getScan,
  listAlbums,
  startScan,
  type AlbumFilter,
  type AlbumPage,
  type AlbumQuery,
  type PlayableTrack,
  type ScanState,
} from './api'
import { ArtistNames } from './ArtistNames'
import { RecentEdits } from './RecentEdits'
import { RenameArtistModal } from './RenameArtistModal'
import { RELEASE_SOURCE_NAMES, trackCount } from './releaseRows'
import { ScanControl } from './ScanControl'
import { readingProgress } from './scanText'
import { TrackModal } from './TrackModal'

const SCAN_POLL_RUNNING_MS = 1500
const SCAN_POLL_IDLE_MS = 15000
const SEARCH_DELAY_MS = 250

const FILTERS: { key: AlbumFilter; label: string }[] = [
  { key: 'missing', label: 'Has Missing tracks' },
  { key: 'scattered', label: 'Scattered' },
  { key: 'unlinked', label: 'No Release linked' },
  { key: 'pending_move', label: 'Pending moves' },
]

export default function LibraryPage() {
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState<AlbumQuery>({ q: '', artist: null, filters: [] })
  const [page, setPage] = useState<AlbumPage | null>(null)
  const [loadingMore, setLoadingMore] = useState(false)
  const [expanded, setExpanded] = useState<number | null>(null)
  // Per album, bumped by Change cover so its image is fetched again.
  const [coverVersions, setCoverVersions] = useState<Record<number, number>>({})
  const [error, setError] = useState<string | null>(null)
  const [scan, setScan] = useState<ScanState | null>(null)
  const [starting, setStarting] = useState(false)
  // The track in the floating preview player; it stays while albums open and close.
  const [preview, setPreview] = useState<PlayableTrack | null>(null)
  // Bumped to load the first page again (a scan read more files, or finished).
  const [reload, setReload] = useState(0)
  // The track open in the track modal.
  const [editing, setEditing] = useState<number | null>(null)
  // The album open in Edit album.
  const [editingAlbum, setEditingAlbum] = useState<{ id: number; name: string | null } | null>(null)
  // The artist open in Rename artist.
  const [renaming, setRenaming] = useState<string | null>(null)
  // Bumped when an edit, an Undo or a Pending move changed the library: the open album and
  // Recent edits load again.
  const [edits, setEdits] = useState(0)
  // Bumped each time the first page has loaded again: the open album reloads only then, so an
  // album an edit (or its Undo) gave a new id is closed rather than fetched under its old id.
  const [listLoads, setListLoads] = useState(0)
  const request = useRef(0)

  const changed = useCallback(() => {
    setEdits((n) => n + 1)
    setReload((n) => n + 1)
  }, [])

  // The search box asks the server once typing pauses.
  useEffect(() => {
    const timer = setTimeout(() => setQuery((prev) => (prev.q === search ? prev : { ...prev, q: search })), SEARCH_DELAY_MS)
    return () => clearTimeout(timer)
  }, [search])

  useEffect(() => {
    const mine = ++request.current
    listAlbums(query)
      .then((loaded) => {
        if (mine !== request.current) return
        setPage(loaded)
        setListLoads((n) => n + 1)
        setError(null)
      })
      .catch((err) => {
        if (mine === request.current) setError(err instanceof Error ? err.message : String(err))
      })
  }, [query, reload])

  async function loadMore() {
    if (!page?.next_cursor) return
    const mine = request.current
    setLoadingMore(true)
    try {
      const more = await listAlbums(query, page.next_cursor)
      if (mine === request.current) {
        setPage((prev) => (prev ? { ...more, albums: [...prev.albums, ...more.albums] } : more))
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setLoadingMore(false)
    }
  }

  // The scan state: polled fast while a scan runs (the first scan's albums appear as it reads),
  // slowly otherwise (the hourly scan). The album list reloads whenever the scan moved on.
  const lastSeen = useRef<string | null>(null)
  const pollScan = useCallback(async () => {
    try {
      const state = await getScan()
      setScan(state)
      const seen = `${state.finished_at}|${state.running ? (state.progress?.done ?? 0) : 'idle'}`
      if (lastSeen.current !== null && lastSeen.current !== seen && (!state.first_scan_done || !state.running)) {
        setReload((n) => n + 1)
      }
      lastSeen.current = seen
    } catch {
      // The next poll tries again; the table still works without the scan state.
    }
  }, [])

  const scanRunning = scan?.running ?? false
  useEffect(() => {
    void pollScan()
    const interval = setInterval(pollScan, scanRunning ? SCAN_POLL_RUNNING_MS : SCAN_POLL_IDLE_MS)
    return () => clearInterval(interval)
  }, [pollScan, scanRunning])

  async function rescan(full: boolean) {
    setStarting(true)
    try {
      await startScan(full)
      await pollScan()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setStarting(false)
    }
  }

  // An opened album's tracklist arrived (or was refreshed, linked or unlinked): its row shows its
  // source and `have/total` at once.
  const showReleaseCounts = useCallback(
    (albumId: number, counts: ReleaseCounts) => {
      setPage((prev) =>
        prev ? { ...prev, albums: prev.albums.map((a) => (a.id === albumId ? { ...a, ...counts } : a)) } : prev,
      )
    },
    [],
  )

  function filterByArtist(name: string) {
    setExpanded(null)
    setQuery((prev) => ({ ...prev, artist: name }))
  }

  function toggleFilter(key: AlbumFilter) {
    setQuery((prev) => ({
      ...prev,
      filters: prev.filters.includes(key) ? prev.filters.filter((f) => f !== key) : [...prev.filters, key],
    }))
  }

  const firstScanRunning = scan != null && !scan.first_scan_done && scan.running
  const narrowed = query.q !== '' || query.artist !== null || query.filters.length > 0

  return (
    <section className={`space-y-4 ${preview ? 'pb-36 md:pb-28' : ''}`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h1 className="text-2xl font-bold text-fg">Library</h1>
        <ScanControl scan={scan} starting={starting} onRescan={rescan} />
      </div>

      {firstScanRunning && scan.progress && (
        <p role="status" className="rounded border border-line bg-raised px-3 py-2 text-sm">
          {readingProgress(scan.progress)}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search albums, artists, tracks"
          aria-label="Search the library"
          className={`${INPUT} w-full px-2 py-1 sm:w-72`}
        />
        {page &&
          FILTERS.map((f) => {
            const on = query.filters.includes(f.key)
            return (
              <button
                key={f.key}
                type="button"
                aria-pressed={on}
                onClick={() => toggleFilter(f.key)}
                className={`rounded-full border px-2.5 py-0.5 text-xs ${
                  on ? 'border-accent bg-accent text-accent-fg' : 'border-line hover:bg-fg/5'
                }`}
              >
                {f.label} · {page.counts[f.key].toLocaleString('en-US')}
              </button>
            )
          })}
      </div>

      {query.artist && (
        <div
          aria-label="Artist"
          className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded border border-line bg-raised px-3 py-2"
        >
          <span className="text-lg font-bold break-words">{query.artist}</span>
          {page?.artist && (
            <span className="text-sm text-muted">
              {plural(page.artist.albums, 'album')} · {plural(page.artist.tracks, 'track')}
            </span>
          )}
          <button type="button" onClick={() => setRenaming(query.artist)} className={`${BUTTON_SECONDARY} ml-auto`}>
            Rename artist…
          </button>
          <button
            type="button"
            aria-label="Show every artist"
            className="text-muted hover:text-fg"
            onClick={() => setQuery((prev) => ({ ...prev, artist: null }))}
          >
            ✕
          </button>
        </div>
      )}

      {error && <p className="text-sm text-danger">{error}</p>}

      {page === null ? (
        !error && <p className="text-muted">Loading…</p>
      ) : page.albums.length === 0 ? (
        narrowed ? (
          <p className="text-muted">No albums match.</p>
        ) : (
          !firstScanRunning && (
            <div className="rounded border border-dashed border-line px-6 py-10 text-center">
              <p className="font-semibold">No music found.</p>
              <p className="mt-1 text-sm break-all text-muted">
                Bears reads your library from <code>{page.music_folder}</code>.
              </p>
            </div>
          )
        )
      ) : (
        <>
          <table className="w-full table-fixed rounded border border-line bg-raised text-sm">
            <thead className="text-left text-xs text-muted">
              <tr className="border-b border-line">
                <th className="w-14 p-2">
                  <span className="sr-only">Cover</span>
                </th>
                <th className="p-2">Album</th>
                <th className="hidden p-2 md:table-cell">Album artist</th>
                <th className="hidden w-16 p-2 md:table-cell">Year</th>
                <th className="w-16 p-2">Tracks</th>
                <th className="hidden w-24 p-2 md:table-cell">Release</th>
                <th className="hidden w-28 p-2 md:table-cell">Flags</th>
              </tr>
            </thead>
            <tbody>
              {page.albums.map((album) => {
                const open = expanded === album.id
                const count = trackCount(album)
                const artist = (
                  <ArtistNames display={album.album_artist} names={album.album_artist_names} onArtist={filterByArtist} />
                )
                return (
                  <Fragment key={album.id}>
                    <tr
                      onClick={() => setExpanded(open ? null : album.id)}
                      className={`cursor-pointer border-b border-line align-top ${open ? 'bg-fg/5' : 'hover:bg-fg/5'}`}
                    >
                      <td className="p-2">
                        <CoverArt url={albumCoverUrl(album.id, coverVersions[album.id])} size="sm" />
                      </td>
                      <td className="p-2">
                        <button
                          type="button"
                          aria-expanded={open}
                          onClick={(e) => {
                            e.stopPropagation()
                            setExpanded(open ? null : album.id)
                          }}
                          className="text-left font-semibold break-words"
                        >
                          <span aria-hidden="true" className="text-muted">
                            {open ? '▾ ' : '▸ '}
                          </span>
                          {album.album ?? <span className="font-normal text-muted italic">no album name</span>}
                        </button>
                        <span className="block text-xs break-words text-muted md:hidden">{artist}</span>
                        {album.scattered && (
                          <span className="mt-1 mr-1 inline-block md:hidden">
                            <ScatteredBadge />
                          </span>
                        )}
                        {album.pending_move && (
                          <span className="mt-1 inline-block md:hidden">
                            <PendingMoveBadge />
                          </span>
                        )}
                      </td>
                      <td className="hidden p-2 break-words md:table-cell">{artist}</td>
                      <td className="hidden p-2 tabular-nums md:table-cell">{album.year ?? ''}</td>
                      <td className={`p-2 tabular-nums ${count.missing ? 'text-warning' : ''}`}>
                        <span title={count.missing ? plural(album.missing_count ?? 0, 'Missing track') : undefined}>
                          {count.text}
                        </span>
                      </td>
                      <td className="hidden p-2 text-xs text-muted md:table-cell">
                        {album.release_source ? RELEASE_SOURCE_NAMES[album.release_source] : ''}
                      </td>
                      <td className="hidden space-y-1 p-2 md:table-cell">
                        {album.scattered && <ScatteredBadge />}
                        {album.pending_move && <PendingMoveBadge />}
                      </td>
                    </tr>
                    {open && (
                      <tr className="border-b border-line">
                        <td colSpan={7} className="bg-surface p-3 md:pl-16">
                          <AlbumTracks
                            albumId={album.id}
                            onArtist={filterByArtist}
                            playingId={preview?.id ?? null}
                            onPlay={setPreview}
                            onOpen={setEditing}
                            onEditAlbum={(id, name) => setEditingAlbum({ id, name })}
                            onAlbumEdited={(done) => {
                              // Written ids give the album a new id: keep it open under that one.
                              if (done.album_id !== null) setExpanded(done.album_id)
                              changed()
                            }}
                            reloadKey={listLoads}
                            onRelease={showReleaseCounts}
                            onCoverChanged={() => {
                              setCoverVersions((v) => ({ ...v, [album.id]: (v[album.id] ?? 0) + 1 }))
                              changed()
                            }}
                          />
                        </td>
                      </tr>
                    )}
                  </Fragment>
                )
              })}
            </tbody>
          </table>
          <div className="flex items-center justify-between gap-2 text-xs text-muted">
            <span>
              {page.albums.length.toLocaleString('en-US')} of {plural(page.total, 'album')}
            </span>
            {page.next_cursor && (
              <button type="button" disabled={loadingMore} onClick={loadMore} className={BUTTON_SECONDARY}>
                {loadingMore ? 'Loading…' : 'Show more albums'}
              </button>
            )}
          </div>
        </>
      )}
      <RecentEdits version={edits} onChanged={changed} />
      {editing !== null && (
        <TrackModal
          key={editing}
          trackId={editing}
          onClose={() => setEditing(null)}
          onSaved={changed}
          playingId={preview?.id ?? null}
          onPlay={setPreview}
        />
      )}
      {editingAlbum !== null && (
        <AlbumModal
          key={editingAlbum.id}
          albumId={editingAlbum.id}
          name={editingAlbum.name}
          onClose={() => setEditingAlbum(null)}
          onSaved={(done) => {
            // A renamed album has a new id: keep it open under that one.
            if (done.album_id !== null && expanded === editingAlbum.id) setExpanded(done.album_id)
            changed()
          }}
        />
      )}
      {renaming !== null && (
        <RenameArtistModal
          key={renaming}
          name={renaming}
          onClose={() => setRenaming(null)}
          onRenamed={(newName) => {
            // The strip follows the artist to its new name; albums that got a new id close.
            setExpanded(null)
            setQuery((prev) => (prev.artist === renaming ? { ...prev, artist: newName } : prev))
            changed()
          }}
        />
      )}
      {preview && <FloatingPlayer track={previewTrack(preview)} onClose={() => setPreview(null)} />}
    </section>
  )
}

function previewTrack(track: PlayableTrack): PreviewTrack {
  return {
    key: String(track.id),
    src: trackAudioUrl(track.id),
    fileName: `.${track.format}`,
    title: track.title,
    artist: track.artist,
  }
}

function ScatteredBadge() {
  return (
    <span
      title="Its tracks sit in more than one folder"
      className="inline-flex items-center rounded-full border border-warning/50 px-2 py-px text-[0.6875rem] whitespace-nowrap text-warning"
    >
      Scattered
    </span>
  )
}

function PendingMoveBadge() {
  return (
    <span
      title="A track waits for Navidrome to rescan before Bears moves it"
      className="inline-flex items-center rounded-full border border-warning/50 px-2 py-px text-[0.6875rem] whitespace-nowrap text-warning"
    >
      Pending move
    </span>
  )
}

function plural(n: number, word: string): string {
  return `${n.toLocaleString('en-US')} ${word}${n === 1 ? '' : 's'}`
}
