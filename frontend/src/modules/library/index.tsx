import { Fragment, useCallback, useEffect, useRef, useState } from 'react'
import { AlbumComment } from '../../shared/AlbumComment'
import { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { CoverArt } from '../../shared/CoverArt'
import { FloatingPlayer, type PreviewTrack } from '../../shared/FloatingPlayer'
import { AlbumModal } from './AlbumModal'
import { AlbumTracks, type ReleaseCounts } from './AlbumTracks'
import {
  albumCoverUrl,
  albumRows,
  trackAudioUrl,
  getScan,
  linkProposals,
  listAlbums,
  listLeftoverFolders,
  startScan,
  unlinkRelease,
  type AlbumFilter,
  type AlbumPage,
  type AlbumQuery,
  type LeftoverFolder,
  type LibraryAlbum,
  type PlayableTrack,
  type Proposal,
  type ScanState,
} from './api'
import { ArtistNames } from './ArtistNames'
import { checkedForLink, proposalDetails } from './linkAll'
import { LEFTOVER_FOLDERS_ID, LeftoverFolders } from './LeftoverFolders'
import { LinkAllControl } from './LinkAllControl'
import { RecentEdits } from './RecentEdits'
import { RenameArtistModal } from './RenameArtistModal'
import { RELEASE_SOURCE_NAMES, trackCount } from './releaseRows'
import { ScanControl } from './ScanControl'
import { SpellingsPanel } from './SpellingsPanel'
import { renameOnto } from './spellingsText'
import { patchIsDue, scanFraction, scanListAction, showsFirstScan } from './scanReload'
import { readingProgress } from './scanText'
import { TrackModal } from './TrackModal'

const SCAN_POLL_RUNNING_MS = 1500
const SCAN_POLL_IDLE_MS = 15000
const SEARCH_DELAY_MS = 250
// The most album ids `GET /api/library/albums/rows` takes at once.
const ROWS_AT_ONCE = 500

const FILTERS: { key: AlbumFilter; label: string }[] = [
  { key: 'missing', label: 'Has Missing tracks' },
  { key: 'scattered', label: 'Scattered' },
  { key: 'unlinked', label: 'No Release linked' },
  { key: 'pending_move', label: 'Pending moves' },
  { key: 'proposed', label: 'Release proposed' },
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
  const [editingAlbum, setEditingAlbum] = useState<{ id: number; name: string | null; comment: string | null } | null>(
    null,
  )
  // The artist open in Rename artist: `also` and `newName` when Use this spelling opened it.
  const [renaming, setRenaming] = useState<{ name: string; also?: string[]; newName?: string } | null>(null)
  // Bumped when an edit, an Undo or a Pending move changed the library: the open album and
  // Recent edits load again.
  const [edits, setEdits] = useState(0)
  // Bumped each time the first page has loaded again: the open album reloads only then, so an
  // album an edit (or its Undo) gave a new id is closed rather than fetched under its old id.
  const [listLoads, setListLoads] = useState(0)
  const request = useRef(0)
  // Bumped whenever the page writes rows itself (a list load, an opened album's counts, Link
  // checked, Unlink): a row refresh sent before one is stale, and dropped.
  const rowChanges = useRef(0)
  // Reviewing Link all's proposals: the confident ones the user unchecked, the albums linked
  // here (they stay as "Linked · Unlink" until the page is left), and "Link checked" itself.
  const [unchecked, setUnchecked] = useState<Set<number>>(new Set())
  const [confirmed, setConfirmed] = useState<Map<number, LibraryAlbum>>(new Map())
  const [linkingChecked, setLinkingChecked] = useState(false)
  const [linkError, setLinkError] = useState<string | null>(null)
  // The ambiguous album whose "Choose…" opens Link Release as its row expands.
  const [choosing, setChoosing] = useState<number | null>(null)
  // Leftover folders: loaded with the page and after every edit (a move can leave or take one).
  // Dismiss and Bring back load them again too, without touching Recent edits.
  const [leftovers, setLeftovers] = useState<LeftoverFolder[]>([])
  const [dismissedFolders, setDismissedFolders] = useState<string[]>([])
  const [leftoversOpen, setLeftoversOpen] = useState(false)
  const [leftoversReload, setLeftoversReload] = useState(0)

  const reloadList = useCallback(() => setReload((n) => n + 1), [])

  // A link, unlink or Gather changed what the filter chips count, or an album's Scattered flag:
  // fetch the first page again for those alone, leaving the rows (and the open album) as they are.
  const refreshFlags = useCallback(async () => {
    try {
      const fresh = await listAlbums(query)
      const scattered = new Map(fresh.albums.map((a) => [a.id, a.scattered]))
      setPage((prev) =>
        prev
          ? {
              ...prev,
              counts: fresh.counts,
              albums: prev.albums.map((a) => (scattered.has(a.id) ? { ...a, scattered: scattered.get(a.id)! } : a)),
            }
          : prev,
      )
    } catch {
      // The next full load brings them.
    }
  }, [query])

  const changed = useCallback(() => {
    setEdits((n) => n + 1)
    setReload((n) => n + 1)
  }, [])

  useEffect(() => {
    let stale = false // a newer load started: its answer is the one to show
    listLeftoverFolders()
      .then((loaded) => {
        if (stale) return
        setLeftovers(loaded.folders)
        setDismissedFolders(loaded.dismissed.map((d) => d.path))
      })
      .catch(() => {
        // The next edit loads them again; the page works without them.
      })
    return () => {
      stale = true
    }
  }, [edits, leftoversReload])

  function showLeftovers() {
    setLeftoversOpen(true)
    document.getElementById(LEFTOVER_FOLDERS_ID)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  // The search box asks the server once typing pauses.
  useEffect(() => {
    const timer = setTimeout(() => setQuery((prev) => (prev.q === search ? prev : { ...prev, q: search })), SEARCH_DELAY_MS)
    return () => clearTimeout(timer)
  }, [search])

  // The list waits for the first scan-state poll (tried, even if it failed): while the first scan
  // reads the files, the page shows its progress instead and fetches no list.
  const [scanKnown, setScanKnown] = useState(false)
  const waiting = showsFirstScan(scan)
  const listShown = scanKnown && !waiting

  useEffect(() => {
    if (!listShown) return
    const mine = ++request.current
    listAlbums(query)
      .then((loaded) => {
        if (mine !== request.current) return
        rowChanges.current++
        setPage(loaded)
        setListLoads((n) => n + 1)
        setError(null)
      })
      .catch((err) => {
        if (mine === request.current) setError(err instanceof Error ? err.message : String(err))
      })
  }, [query, reload, listShown])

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

  // The rows shown, for Getting tracklists' refresh (`pollScan` is made once).
  const shownIds = useRef<number[]>([])
  useEffect(() => {
    shownIds.current = [...new Set([...(page?.albums ?? []).map((a) => a.id), ...confirmed.keys()])]
  }, [page, confirmed])

  // Getting tracklists' counts arrive album by album: the rows shown take theirs in place, with
  // no reload (no reorder, covers left alone, the open album not fetched again).
  const patchRows = useCallback(async () => {
    const ids = shownIds.current
    if (ids.length === 0) return
    const before = rowChanges.current
    try {
      // The route takes ROWS_AT_ONCE ids a call; Load more can show more rows than that.
      const chunks = []
      for (let i = 0; i < ids.length; i += ROWS_AT_ONCE) chunks.push(ids.slice(i, i + ROWS_AT_ONCE))
      const fresh = new Map((await Promise.all(chunks.map(albumRows))).flat().map((a) => [a.id, a]))
      if (rowChanges.current !== before) return // the page changed rows meanwhile: theirs win
      const update = (a: LibraryAlbum): LibraryAlbum => {
        const f = fresh.get(a.id)
        return f
          ? {
              ...a,
              release_source: f.release_source,
              release_track_count: f.release_track_count,
              missing_count: f.missing_count,
              proposal: f.proposal,
            }
          : a
      }
      setPage((prev) => (prev ? { ...prev, albums: prev.albums.map(update) } : prev))
      setConfirmed((c) => (c.size === 0 ? c : new Map([...c].map(([id, a]) => [id, update(a)]))))
    } catch {
      // The next refresh, or the reload when Getting tracklists ends, brings them.
    }
  }, [])

  // The scan state: polled fast while a scan or Getting tracklists runs, slowly otherwise (the
  // hourly scan). The list loads again only when a scan, or Getting tracklists, finishes
  // (`scanListAction`).
  const lastScan = useRef<ScanState | null>(null)
  const patchDue = useRef(false)
  const lastPatchAt = useRef<number | null>(null)
  const pollScan = useCallback(async () => {
    try {
      const state = await getScan()
      setScan(state)
      const action = scanListAction(lastScan.current, state)
      lastScan.current = state
      if (action === 'reload') {
        patchDue.current = false
        setReload((n) => n + 1)
      } else if (action === 'patch') {
        patchDue.current = true
      }
      if (patchDue.current && patchIsDue(lastPatchAt.current, Date.now())) {
        patchDue.current = false
        lastPatchAt.current = Date.now()
        void patchRows()
      }
    } catch {
      // The next poll tries again; the table still works without the scan state.
    } finally {
      setScanKnown(true)
    }
  }, [patchRows])

  const scanRunning = (scan?.running ?? false) || scan?.tracklists != null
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
      rowChanges.current++
      const update = (a: LibraryAlbum): LibraryAlbum => ({ ...a, ...counts, proposal: counts.release_source ? null : a.proposal })
      setPage((prev) => {
        if (!prev) return prev
        const row = prev.albums.find((a) => a.id === albumId)
        // Linked from its proposal (Choose…): it stays in the review as "Linked".
        if (row?.proposal && counts.release_source) {
          setConfirmed((c) => new Map(c).set(albumId, update(row)))
        }
        return { ...prev, albums: prev.albums.map((a) => (a.id === albumId ? update(a) : a)) }
      })
      setConfirmed((c) => (c.has(albumId) ? new Map(c).set(albumId, update(c.get(albumId)!)) : c))
    },
    [],
  )

  async function linkChecked(ids: number[]) {
    setLinkingChecked(true)
    setLinkError(null)
    try {
      const { linked } = await linkProposals(ids)
      const byId = new Map(linked.map((l) => [l.album_id, l]))
      const update = (a: LibraryAlbum): LibraryAlbum => {
        const l = byId.get(a.id)
        return l
          ? {
              ...a,
              release_source: l.release_source,
              release_track_count: l.release_track_count,
              missing_count: l.missing_count,
              proposal: null,
            }
          : a
      }
      rowChanges.current++
      setConfirmed((c) => {
        const next = new Map(c)
        for (const a of page?.albums ?? []) if (byId.has(a.id)) next.set(a.id, update(a))
        return next
      })
      setPage((prev) => (prev ? { ...prev, albums: prev.albums.map(update) } : prev))
      setEdits((n) => n + 1) // an open album shows its link
      void refreshFlags()
      if (linked.length < ids.length) setLinkError('Some albums changed since they were proposed: they were left out.')
    } catch (err) {
      setLinkError(errorDetail(err))
    } finally {
      setLinkingChecked(false)
    }
  }

  async function unlinkConfirmed(albumId: number) {
    try {
      await unlinkRelease(albumId)
      rowChanges.current++
      const unlinked = { release_source: null, release_track_count: null, missing_count: null }
      setConfirmed((c) => {
        const next = new Map(c)
        next.delete(albumId)
        return next
      })
      setPage((prev) =>
        prev ? { ...prev, albums: prev.albums.map((a) => (a.id === albumId ? { ...a, ...unlinked } : a)) } : prev,
      )
      setEdits((n) => n + 1)
      void refreshFlags()
    } catch (err) {
      setLinkError(errorDetail(err))
    }
  }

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

  const narrowed = query.q !== '' || query.artist !== null || query.filters.length > 0
  const reviewing = query.filters.includes('proposed')
  // In the review, albums linked here stay listed (first) even once the list no longer has them.
  const shown = page
    ? reviewing
      ? [...[...confirmed.values()].filter((c) => !page.albums.some((a) => a.id === c.id)), ...page.albums]
      : page.albums
    : []
  const checked = checkedForLink(shown, unchecked)

  function toggleAlbum(albumId: number, open: boolean) {
    setChoosing(null)
    setExpanded(open ? null : albumId)
  }

  function toggleChecked(albumId: number) {
    setUnchecked((prev) => {
      const next = new Set(prev)
      if (next.has(albumId)) next.delete(albumId)
      else next.add(albumId)
      return next
    })
  }

  return (
    <section className={`space-y-4 ${preview ? 'pb-36 md:pb-28' : ''}`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <h1 className="text-2xl font-bold text-fg">Library</h1>
        <div className="flex flex-wrap items-start justify-end gap-x-4 gap-y-2">
          <LinkAllControl onProposed={reloadList} />
          <ScanControl scan={scan} starting={starting} onRescan={rescan} />
        </div>
      </div>

      {waiting ? (
        <FirstScanProgress progress={scan?.progress ?? null} />
      ) : (
        <>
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
            {leftovers.length > 0 && (
              <button
                type="button"
                onClick={showLeftovers}
                className="rounded-full border border-line px-2.5 py-0.5 text-xs text-muted hover:bg-fg/5 hover:text-fg"
              >
                Leftover folders · {leftovers.length.toLocaleString('en-US')}
              </button>
            )}
          </div>

          <SpellingsPanel
            version={listLoads}
            onUse={(spellings, keep) => setRenaming(renameOnto(spellings, keep))}
          />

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
              <button type="button" onClick={() => setRenaming(query.artist ? { name: query.artist } : null)} className={`${BUTTON_SECONDARY} ml-auto`}>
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

          {reviewing && page && (
            <div
              aria-label="Review proposed Releases"
              className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded border border-line bg-raised px-3 py-2 text-sm"
            >
              <button
                type="button"
                disabled={linkingChecked || checked.length === 0}
                onClick={() => linkChecked(checked)}
                className={BUTTON_PRIMARY}
              >
                {linkingChecked ? 'Linking…' : `Link checked · ${checked.length.toLocaleString('en-US')}`}
              </button>
              <span className="text-xs text-muted">Only Bears keeps these links: no file changes. Unlink any time.</span>
              {linkError && <span className="text-xs text-danger">{linkError}</span>}
            </div>
          )}

          {page === null ? (
            !error && <p className="text-muted">Loading…</p>
          ) : shown.length === 0 ? (
            narrowed ? (
              <p className="text-muted">No albums match.</p>
            ) : (
              <div className="rounded border border-dashed border-line px-6 py-10 text-center">
                <p className="font-semibold">No music found.</p>
                <p className="mt-1 text-sm break-all text-muted">
                  Bears reads your library from <code>{page.music_folder}</code>.
                </p>
              </div>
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
                  {shown.map((album) => {
                    const open = expanded === album.id
                    const count = trackCount(album)
                    const artist = (
                      <ArtistNames display={album.album_artist} names={album.album_artist_names} onArtist={filterByArtist} />
                    )
                    return (
                      <Fragment key={album.id}>
                        <tr
                          onClick={() => toggleAlbum(album.id, open)}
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
                                toggleAlbum(album.id, open)
                              }}
                              className="text-left font-semibold break-words"
                            >
                              <span aria-hidden="true" className="text-muted">
                                {open ? '▾ ' : '▸ '}
                              </span>
                              {album.album ?? <span className="font-normal text-muted italic">no album name</span>}
                              <AlbumComment comment={album.album_comment} />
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
                            {confirmed.has(album.id) ? (
                              <span className="mt-1 block text-xs" onClick={(e) => e.stopPropagation()}>
                                <span className="text-success">Linked</span>
                                {' · '}
                                <button
                                  type="button"
                                  onClick={() => unlinkConfirmed(album.id)}
                                  className="text-muted underline-offset-2 hover:text-fg hover:underline"
                                >
                                  Unlink
                                </button>
                              </span>
                            ) : (
                              album.proposal && (
                                <ProposalLine
                                  proposal={album.proposal}
                                  checkable={reviewing}
                                  checked={!unchecked.has(album.id)}
                                  onToggle={() => toggleChecked(album.id)}
                                  onChoose={() => {
                                    setChoosing(album.id)
                                    setExpanded(album.id)
                                  }}
                                />
                              )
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
                                key={choosing === album.id ? 'choosing' : 'open'}
                                albumId={album.id}
                                onArtist={filterByArtist}
                                playingId={preview?.id ?? null}
                                onPlay={setPreview}
                                onOpen={setEditing}
                                onEditAlbum={(id, name) => setEditingAlbum({ id, name, comment: album.album_comment ?? null })}
                                onAlbumEdited={(done) => {
                                  // Written ids give the album a new id: keep it open under that one.
                                  if (done.album_id !== null) setExpanded(done.album_id)
                                  changed()
                                }}
                                reloadKey={listLoads}
                                onRelease={showReleaseCounts}
                                onFlagsChanged={refreshFlags}
                                chooseOnOpen={choosing === album.id}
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
        </>
      )}
      <LeftoverFolders
        folders={leftovers}
        dismissed={dismissedFolders}
        open={leftoversOpen}
        onOpenChange={setLeftoversOpen}
        onChanged={() => setEdits((n) => n + 1)}
        onListChanged={() => setLeftoversReload((n) => n + 1)}
      />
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
          comment={editingAlbum.comment}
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
          key={[renaming.name, ...(renaming.also ?? [])].join('|')}
          name={renaming.name}
          also={renaming.also}
          initialName={renaming.newName}
          onClose={() => setRenaming(null)}
          onRenamed={(newName) => {
            // The strip follows the artist to its new name; albums that got a new id close.
            setExpanded(null)
            const old = [renaming.name, ...(renaming.also ?? [])]
            setQuery((prev) => (prev.artist !== null && old.includes(prev.artist) ? { ...prev, artist: newName } : prev))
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

/** Under an album's title: what Link all proposes for it. In the review, a confident one has its
 * checkbox (checked unless the user unchecked it) and an ambiguous one "Choose…". */
function ProposalLine({
  proposal,
  checkable,
  checked,
  onToggle,
  onChoose,
}: {
  proposal: Proposal
  checkable: boolean
  checked: boolean
  onToggle: () => void
  onChoose: () => void
}) {
  if (proposal.kind === 'ambiguous') {
    return (
      <span className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted" onClick={(e) => e.stopPropagation()}>
        Several Releases fit
        <button type="button" onClick={onChoose} className={BUTTON_SECONDARY}>
          Choose…
        </button>
      </span>
    )
  }
  const text = (
    <>
      <span className="text-muted">Proposed: </span>
      <span className="break-words">{proposal.title ?? 'Untitled Release'}</span>
      <span className="block text-muted">{proposalDetails(proposal).join(' · ')}</span>
    </>
  )
  if (!checkable) return <span className="mt-1 block text-xs">{text}</span>
  return (
    <label className="mt-1 flex cursor-pointer items-start gap-2 text-xs" onClick={(e) => e.stopPropagation()}>
      <input type="checkbox" checked={checked} onChange={onToggle} className="mt-0.5 accent-accent" />
      <span className="min-w-0">{text}</span>
    </label>
  )
}

/** In place of the album list while the first scan reads the files: the list appears, complete,
 * when it's done. The bar pulses while the scan hasn't counted the files yet. */
function FirstScanProgress({ progress }: { progress: { done: number; total: number | null } | null }) {
  const fraction = scanFraction(progress)
  const label = readingProgress(progress ?? { done: 0, total: null })
  return (
    <div className="rounded border border-line bg-raised px-6 py-10 text-center">
      <p className="font-semibold">Reading your library for the first time</p>
      <p className="mt-1 text-sm text-muted">Please wait: your albums show here once every file is read.</p>
      <div
        role="progressbar"
        aria-label="Reading your library"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={fraction === null ? undefined : Math.round(fraction * 100)}
        className="mx-auto mt-4 h-1.5 w-full max-w-md overflow-hidden rounded bg-line"
      >
        <div
          className={`h-full bg-accent ${fraction === null ? 'w-full animate-pulse' : ''}`}
          style={fraction === null ? undefined : { width: `${Math.round(fraction * 100)}%` }}
        />
      </div>
      <p role="status" className="mt-2 text-sm">
        {label}
      </p>
    </div>
  )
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
