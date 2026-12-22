import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { ChangeCover } from '../../shared/ChangeCover'
import { getCoverArtMode, type CoverArtMode, type LinkPick } from '../../shared/covers'
import { errorDetail } from '../../shared/errorDetail'
import { BUTTON_SECONDARY } from '../../shared/controls'
import {
  changeAlbumCover,
  findDownload,
  getAlbum,
  getAlbumProposal,
  getAlbumRelease,
  redownloadTrack,
  refreshAlbumRelease,
  searchCovers,
  undoEdit,
  unlinkRelease,
  uploadAlbumCover,
  type AlbumDetail,
  type AlbumEdited,
  type AlbumProposal,
  type AlbumRelease,
  type DownloadState,
  type EditDone,
  type LibraryAlbum,
  type PlayableTrack,
} from './api'
import { ArtistNames } from './ArtistNames'
import { coverChangeNote } from './coverNote'
import { downloadLabel, findAllMissing } from './downloadText'
import { FindRelease, ReleasePairs } from './FindRelease'
import { GatherPanel } from './GatherPanel'
import { proposalDetails } from './linkAll'
import { RELEASE_SOURCE_NAMES, withMissingTracks } from './releaseRows'
import { trackLength } from '../../shared/trackLength'
import { WriteRelease } from './WriteRelease'

type Props = {
  albumId: number
  onArtist: (name: string) => void
  /** The track in the preview player, if any. */
  playingId: number | null
  onPlay: (track: PlayableTrack) => void
  /** Open the track modal. */
  onOpen: (trackId: number) => void
  /** Open Edit album. */
  onEditAlbum: (albumId: number, name: string | null) => void
  /** An album-wide edit made here went through (Write Release to files): the album may have a
   * new id. */
  onAlbumEdited: (done: AlbumEdited) => void
  /** Bumped when an edit elsewhere on the page may have changed this album. */
  reloadKey: number
  /** The album's cover changed (or a change was undone): the table reloads its image. */
  onCoverChanged: () => void
  /** The Release's tracklist arrived, or the album was linked or unlinked: the table row can
   * show its source and `have/total`. */
  onRelease: (albumId: number, release: ReleaseCounts) => void
  /** A link, an unlink or a Gather changed what the filter chips count (or the Scattered
   * flag): the table refreshes them. */
  onFlagsChanged: () => void
  /** Open "Choose…" at once when the album's Proposed Release is ambiguous. */
  chooseOnOpen?: boolean
}

export type ReleaseCounts = Pick<LibraryAlbum, 'release_source' | 'release_track_count' | 'missing_count'>

function countsOf(release: AlbumRelease): ReleaseCounts {
  return {
    release_source: release.source,
    release_track_count: release.total,
    missing_count: release.total - release.matched,
  }
}

/** The last Change cover on this album, offering its Undo until that's done. */
type CoverEdit = { entryId: number; undone: boolean; error: string | null }

type ReleaseState =
  | { state: 'none' }
  | { state: 'loading' }
  | { state: 'failed' }
  | { state: 'loaded'; release: AlbumRelease; refreshing: boolean }

/** An album row expanded in place: the Release line, the Scattered note (with Gather) and the
 * tracklist, with the Release's Missing tracks greyed in their place; a track row opens the
 * track modal. */
export function AlbumTracks({
  albumId,
  onArtist,
  playingId,
  onPlay,
  onOpen,
  onEditAlbum,
  onAlbumEdited,
  reloadKey,
  onRelease,
  onFlagsChanged,
  onCoverChanged,
  chooseOnOpen = false,
}: Props) {
  const [album, setAlbum] = useState<AlbumDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [gathering, setGathering] = useState(false)
  const [version, setVersion] = useState(0)
  const [mode, setMode] = useState<CoverArtMode>('embedded')
  const [coverEdit, setCoverEdit] = useState<CoverEdit | null>(null)
  const [downloadError, setDownloadError] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    getCoverArtMode()
      .then((loaded) => {
        if (live) setMode(loaded)
      })
      .catch(() => {}) // the note then describes the default mode
    return () => {
      live = false
    }
  }, [])

  function coverChanged(done: EditDone) {
    setCoverEdit({ entryId: done.entry_id, undone: false, error: null })
    onCoverChanged()
    setVersion((v) => v + 1)
  }

  async function undoCover(entryId: number) {
    try {
      await undoEdit(entryId)
      setCoverEdit({ entryId, undone: true, error: null })
      onCoverChanged()
      setVersion((v) => v + 1)
    } catch (err) {
      setCoverEdit({ entryId, undone: false, error: errorDetail(err) })
    }
  }
  const [release, setRelease] = useState<ReleaseState>({ state: 'none' })
  const [attempt, setAttempt] = useState(0)
  const [unlinking, setUnlinking] = useState(false)
  const [unlinkError, setUnlinkError] = useState<string | null>(null)
  const [proposed, setProposed] = useState<{ state: 'none' } | { state: 'loaded'; proposal: AlbumProposal }>({
    state: 'none',
  })

  useEffect(() => {
    let live = true
    getAlbum(albumId)
      .then((loaded) => {
        if (live) setAlbum(loaded)
      })
      .catch((err) => {
        if (live) setError(err instanceof Error ? err.message : String(err))
      })
    return () => {
      live = false
    }
  }, [albumId, version, reloadKey])

  const linked = album?.release != null
  useEffect(() => {
    if (!linked) return
    let live = true
    setRelease({ state: 'loading' })
    getAlbumRelease(albumId)
      .then((loaded) => {
        if (!live) return
        setRelease({ state: 'loaded', release: loaded, refreshing: false })
        onRelease(albumId, countsOf(loaded))
      })
      .catch(() => {
        if (live) setRelease({ state: 'failed' })
      })
    return () => {
      live = false
    }
  }, [albumId, linked, attempt, onRelease])

  // Link all's Proposed Release for an unlinked album: its tracklist next to the files, or (when
  // ambiguous) the search results to choose from.
  const hasProposal = album != null && album.release == null && album.proposal != null
  useEffect(() => {
    if (!hasProposal) {
      setProposed({ state: 'none' })
      return
    }
    let live = true
    getAlbumProposal(albumId)
      .then((loaded) => {
        if (live) setProposed({ state: 'loaded', proposal: loaded })
      })
      .catch(() => {
        if (live) setProposed({ state: 'none' }) // dropped meanwhile: shown as unlinked
      })
    return () => {
      live = false
    }
  }, [albumId, hasProposal])

  async function refresh() {
    if (release.state !== 'loaded') return
    setRelease({ ...release, refreshing: true })
    try {
      const loaded = await refreshAlbumRelease(albumId)
      setRelease({ state: 'loaded', release: loaded, refreshing: false })
      onRelease(albumId, countsOf(loaded))
      onFlagsChanged()
    } catch {
      setRelease({ state: 'failed' })
    }
  }

  /** Make Download requests, then load the album and its Release again (quietly: no "Loading"
   * flash) so the rows show their new state. */
  async function requestDownloads(make: () => Promise<unknown>) {
    setDownloadError(null)
    try {
      await make()
    } catch (err) {
      setDownloadError(errorDetail(err))
    }
    setVersion((v) => v + 1)
    if (release.state === 'loaded') {
      getAlbumRelease(albumId)
        .then((loaded) => setRelease({ state: 'loaded', release: loaded, refreshing: false }))
        .catch(() => setRelease({ state: 'failed' }))
    }
  }

  function showLinked(loaded: AlbumRelease) {
    setRelease({ state: 'loaded', release: loaded, refreshing: false })
    setAlbum((prev) =>
      prev ? { ...prev, release: { source: loaded.source, release_id: loaded.release_id, origin: loaded.origin } } : prev,
    )
    onRelease(albumId, countsOf(loaded))
    onFlagsChanged()
  }

  async function unlink() {
    setUnlinkError(null)
    setUnlinking(true)
    try {
      await unlinkRelease(albumId)
      setRelease({ state: 'none' })
      setAlbum((prev) => (prev ? { ...prev, release: null } : prev))
      onRelease(albumId, { release_source: null, release_track_count: null, missing_count: null })
      onFlagsChanged()
    } catch (err) {
      setUnlinkError(errorDetail(err))
    } finally {
      setUnlinking(false)
    }
  }

  if (error) return <p className="text-sm text-danger">{error}</p>
  if (!album) return <p className="text-sm text-muted">Loading tracks…</p>

  const folders = album.scattered_folders
  const tracklist = release.state === 'loaded' ? release.release.tracks : null
  const rows = withMissingTracks(album.tracks, tracklist)
  const multiDisc = rows.some((row) =>
    row.kind === 'track' ? row.track.disc != null && row.track.disc > 1 : row.missing.disc > 1,
  )
  const canFind = album.actions.includes('find_download')
  const toFind = findAllMissing(tracklist?.filter((t) => t.track_id === null) ?? [])
  return (
    <div className="space-y-2">
      <div aria-label="Release" className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
        {album.release ? (
          <>
            <span className="text-muted">{RELEASE_SOURCE_NAMES[album.release.source]}</span>
            {release.state === 'loaded' ? (
              <a
                href={release.release.url}
                target="_blank"
                rel="noreferrer"
                className="font-semibold break-words hover:underline"
              >
                {release.release.title ?? 'Untitled Release'}
              </a>
            ) : (
              <span className="break-all text-muted">{album.release.release_id}</span>
            )}
            {release.state === 'loaded' && (
              <span className="text-xs text-muted">
                {[release.release.date, release.release.type].filter(Boolean).join(' · ')}
              </span>
            )}
            {album.release.origin === 'tags' && <span className="text-xs text-muted">from the files' tags</span>}
            {release.state === 'loaded' && (
              <button type="button" disabled={release.refreshing} onClick={refresh} className={BUTTON_SECONDARY}>
                {release.refreshing ? 'Refreshing…' : 'Refresh Release'}
              </button>
            )}
            {canFind && toFind > 0 && (
              <button
                type="button"
                onClick={() => requestDownloads(() => findDownload(album.id))}
                className={BUTTON_SECONDARY}
              >
                Find all missing ({toFind})
              </button>
            )}
            {album.release.origin === 'hand' && album.release.source === 'musicbrainz' && (
              <WriteRelease albumId={album.id} onWritten={onAlbumEdited} />
            )}
            {album.release.origin === 'hand' && (
              <button type="button" disabled={unlinking} onClick={unlink} className={BUTTON_SECONDARY}>
                Unlink
              </button>
            )}
          </>
        ) : proposed.state === 'loaded' && proposed.proposal.proposal.kind === 'ambiguous' ? (
          <>
            <span className="text-muted">Several Releases fit: choose one</span>
            <FindRelease
              album={album}
              onLinked={showLinked}
              label="Choose…"
              startOpen={chooseOnOpen}
              initialResults={proposed.proposal.results}
            />
          </>
        ) : proposed.state === 'loaded' && proposed.proposal.preview ? (
          <>
            <span className="text-muted">Proposed</span>
            <a
              href={proposed.proposal.preview.url}
              target="_blank"
              rel="noreferrer"
              className="font-semibold break-words hover:underline"
            >
              {proposed.proposal.preview.title ?? 'Untitled Release'}
            </a>
            <span className="text-xs text-muted">{proposalDetails(proposed.proposal.proposal).join(' · ')}</span>
            <FindRelease album={album} onLinked={showLinked} label="Find another Release" />
          </>
        ) : (
          <>
            <span className="text-muted">No Release linked</span>
            <FindRelease album={album} onLinked={showLinked} />
          </>
        )}
      </div>
      {!album.release && proposed.state === 'loaded' && proposed.proposal.preview && (
        <section aria-label="Proposed Release next to your files" className="max-w-2xl space-y-1 text-sm">
          <ReleasePairs preview={proposed.proposal.preview} tracks={album.tracks} />
        </section>
      )}
      {unlinkError && <p className="text-sm text-danger">{unlinkError}</p>}
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <button type="button" onClick={() => onEditAlbum(album.id, album.album)} className={BUTTON_SECONDARY}>
          Edit album
        </button>
        <ChangeCover<LinkPick>
          note={coverChangeNote(mode, album.has_folder_cover, folders !== null)}
          searchQuery={[album.album_artist, album.album].filter(Boolean).join(' ')}
          search={searchCovers}
          chosenUrl={null}
          apply={async (pick) => coverChanged(await changeAlbumCover(album.id, pick))}
          upload={async (file) => coverChanged(await uploadAlbumCover(album.id, file))}
        />
        {coverEdit && (
          <span role="status" className="flex flex-wrap items-center gap-2 text-muted">
            {coverEdit.undone ? 'Cover change undone.' : 'Cover changed.'}
            {!coverEdit.undone && (
              <button type="button" onClick={() => undoCover(coverEdit.entryId)} className={BUTTON_SECONDARY}>
                Undo
              </button>
            )}
            {coverEdit.error && <span className="text-danger">{coverEdit.error}</span>}
          </span>
        )}
      </div>
      {downloadError && <p className="text-sm text-danger">{downloadError}</p>}
      {folders && (
        <div className="text-sm text-warning">
          <p>This album's files are in {folders.length} folders:</p>
          <ul className="ml-4 list-disc break-all">
            {folders.map((folder) => (
              <li key={folder}>{folder}</li>
            ))}
          </ul>
          {!gathering && (
            <button type="button" className={`${BUTTON_SECONDARY} mt-1 text-fg`} onClick={() => setGathering(true)}>
              Gather into one folder…
            </button>
          )}
        </div>
      )}
      {gathering && (
        <GatherPanel albumId={albumId} onMoved={() => {
            setVersion((v) => v + 1)
            onFlagsChanged()
          }} onClose={() => setGathering(false)} />
      )}
      {release.state === 'loading' && (
        <p role="status" className="flex items-center gap-2 text-sm text-muted">
          <span
            aria-hidden="true"
            className="inline-block size-3 animate-spin rounded-full border-2 border-line border-t-accent"
          />
          Loading the Release…
        </p>
      )}
      {release.state === 'failed' && (
        <p className="text-sm text-danger">
          Couldn't load the Release (
          <button type="button" className="underline hover:text-fg" onClick={() => setAttempt((n) => n + 1)}>
            retry
          </button>
          )
        </p>
      )}
      <table aria-label={`Tracks of ${album.album ?? 'this album'}`} className="w-full text-sm">
        <thead className="sr-only">
          <tr>
            <th>Play</th>
            <th>Number</th>
            <th>Title</th>
            <th>Artist</th>
            {folders && <th>Folder</th>}
            <th>Length</th>
            <th>Format</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            if (row.kind === 'missing') {
              const m = row.missing
              return (
                <tr
                  key={`missing-${m.disc}-${m.position}`}
                  aria-label={`Missing track: ${m.title ?? 'untitled'}`}
                  className="border-t border-dashed border-line align-top text-muted opacity-70"
                >
                  <td className="w-7 py-0.5" />
                  <td className="w-12 py-1 pr-2 text-right tabular-nums">
                    {multiDisc ? `${m.disc}-` : ''}
                    {m.position}
                  </td>
                  <td className="py-1 pr-2 break-words italic">
                    {m.title ?? 'no title'}
                    <span className="ml-2 text-xs not-italic">missing</span>
                    {m.download ? (
                      <DownloadStatus
                        state={m.download}
                        row="missing"
                        onRetry={
                          canFind && m.release_track_id !== null
                            ? () => requestDownloads(() => findDownload(album.id, [m.release_track_id!]))
                            : null
                        }
                      />
                    ) : (
                      canFind &&
                      m.release_track_id !== null && (
                        <button
                          type="button"
                          onClick={() => requestDownloads(() => findDownload(album.id, [m.release_track_id!]))}
                          className="ml-2 text-xs not-italic text-fg underline hover:text-accent"
                        >
                          Find download
                        </button>
                      )
                    )}
                    <span className="block text-xs not-italic md:hidden">{m.artist}</span>
                  </td>
                  <td className="hidden py-1 pr-2 break-words md:table-cell">{m.artist}</td>
                  {folders && <td />}
                  <td className="w-14 py-1 pr-2 text-right tabular-nums">{trackLength(m.length)}</td>
                  <td className="hidden w-12 py-1 md:table-cell" />
                </tr>
              )
            }
            const t = row.track
            return (
              <tr
                key={t.id}
                onClick={() => onOpen(t.id)}
                className="cursor-pointer border-t border-line align-top hover:bg-fg/5"
              >
                <td className="w-7 py-0.5">
                  <button
                    type="button"
                    aria-label={`Play ${t.title ?? 'this track'}`}
                    title="Play"
                    aria-pressed={playingId === t.id}
                    onClick={(e) => {
                      e.stopPropagation()
                      onPlay(t)
                    }}
                    className={`rounded px-1.5 py-0.5 text-xs hover:bg-fg/5 ${playingId === t.id ? 'text-accent' : 'text-muted hover:text-fg'}`}
                  >
                    ▶
                  </button>
                </td>
                <td className="w-12 py-1 pr-2 text-right text-muted tabular-nums">
                  {multiDisc && t.disc != null ? `${t.disc}-` : ''}
                  {t.track ?? ''}
                </td>
                <td className="py-1 pr-2 break-words">
                  <button
                    type="button"
                    aria-haspopup="dialog"
                    title="Edit tags"
                    onClick={(e) => {
                      e.stopPropagation()
                      onOpen(t.id)
                    }}
                    className="text-left break-words"
                  >
                    {t.title != null ? t.title : <span className="text-muted italic">no title</span>}
                  </button>
                  {t.pending_move && (
                    <span
                      title="Bears moves this file once Navidrome has rescanned"
                      className="ml-2 inline-flex items-center rounded-full border border-warning/50 px-2 py-px text-[0.6875rem] whitespace-nowrap text-warning"
                    >
                      Moving after Navidrome scan
                    </span>
                  )}
                  {t.download && (
                    <DownloadStatus
                      state={t.download}
                      row="track"
                      onRetry={
                        album.actions.includes('redownload')
                          ? () => requestDownloads(() => redownloadTrack(t.id))
                          : null
                      }
                    />
                  )}
                  <span className="block text-xs text-muted md:hidden">
                    <ArtistNames display={t.artist} names={t.artist_names} onArtist={onArtist} />
                  </span>
                </td>
                <td className="hidden py-1 pr-2 break-words text-muted md:table-cell">
                  <ArtistNames display={t.artist} names={t.artist_names} onArtist={onArtist} />
                </td>
                {folders && <td className="py-1 pr-2 text-xs break-all text-muted">{t.folder}</td>}
                <td className="w-14 py-1 pr-2 text-right text-muted tabular-nums">{trackLength(t.length)}</td>
                <td className="hidden w-12 py-1 text-xs text-muted uppercase md:table-cell">{t.format}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

/** A row's Download request: requested, waiting in import (a link to the importer), or failed
 * with Retry. Clicks stay off the row, which would open the track modal. */
function DownloadStatus({
  state,
  row,
  onRetry,
}: {
  state: DownloadState
  row: 'track' | 'missing'
  onRetry: (() => void) | null
}) {
  const label = downloadLabel(state.status, row)
  const pill = 'ml-2 inline-flex items-center gap-1 rounded-full border px-2 py-px text-[0.6875rem] whitespace-nowrap not-italic'
  if (state.status === 'arrived') {
    return (
      <Link
        to="/importer"
        onClick={(e) => e.stopPropagation()}
        className={`${pill} border-accent/60 text-fg hover:bg-fg/5`}
      >
        {label} →
      </Link>
    )
  }
  if (state.status === 'failed') {
    return (
      <span title={state.error ?? undefined} className={`${pill} border-danger/60 text-danger`}>
        {label}
        {onRetry && (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation()
              onRetry()
            }}
            className="underline hover:text-fg"
          >
            Retry
          </button>
        )}
      </span>
    )
  }
  return <span className={`${pill} border-line text-muted`}>{label}</span>
}
