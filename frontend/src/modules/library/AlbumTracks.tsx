import { useEffect, useState } from 'react'
import { BUTTON_SECONDARY } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import {
  getAlbum,
  getAlbumRelease,
  refreshAlbumRelease,
  unlinkRelease,
  type AlbumDetail,
  type AlbumRelease,
  type LibraryAlbum,
  type LibraryTrack,
} from './api'
import { ArtistNames } from './ArtistNames'
import { FindRelease } from './FindRelease'
import { GatherPanel } from './GatherPanel'
import { RELEASE_SOURCE_NAMES, withMissingTracks } from './releaseRows'
import { trackLength } from './scanText'

type Props = {
  albumId: number
  onArtist: (name: string) => void
  /** The track in the preview player, if any. */
  playingId: number | null
  onPlay: (track: LibraryTrack) => void
  /** The Release's tracklist arrived, or the album was linked or unlinked: the table row can
   * show its source and `have/total`. */
  onRelease: (albumId: number, release: ReleaseCounts) => void
}

export type ReleaseCounts = Pick<LibraryAlbum, 'release_source' | 'release_track_count' | 'missing_count'>

function countsOf(release: AlbumRelease): ReleaseCounts {
  return {
    release_source: release.source,
    release_track_count: release.total,
    missing_count: release.total - release.matched,
  }
}

type ReleaseState =
  | { state: 'none' }
  | { state: 'loading' }
  | { state: 'failed' }
  | { state: 'loaded'; release: AlbumRelease; refreshing: boolean }

/** An album row expanded in place: the Release line, the Scattered note (with Gather) and the
 * tracklist, with the Release's Missing tracks greyed in their place. */
export function AlbumTracks({ albumId, onArtist, playingId, onPlay, onRelease }: Props) {
  const [album, setAlbum] = useState<AlbumDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [gathering, setGathering] = useState(false)
  const [version, setVersion] = useState(0)
  const [release, setRelease] = useState<ReleaseState>({ state: 'none' })
  const [attempt, setAttempt] = useState(0)
  const [unlinking, setUnlinking] = useState(false)
  const [unlinkError, setUnlinkError] = useState<string | null>(null)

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
  }, [albumId, version])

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

  async function refresh() {
    if (release.state !== 'loaded') return
    setRelease({ ...release, refreshing: true })
    try {
      const loaded = await refreshAlbumRelease(albumId)
      setRelease({ state: 'loaded', release: loaded, refreshing: false })
      onRelease(albumId, countsOf(loaded))
    } catch {
      setRelease({ state: 'failed' })
    }
  }

  function showLinked(loaded: AlbumRelease) {
    setRelease({ state: 'loaded', release: loaded, refreshing: false })
    setAlbum((prev) =>
      prev ? { ...prev, release: { source: loaded.source, release_id: loaded.release_id, origin: loaded.origin } } : prev,
    )
    onRelease(albumId, countsOf(loaded))
  }

  async function unlink() {
    setUnlinkError(null)
    setUnlinking(true)
    try {
      await unlinkRelease(albumId)
      setRelease({ state: 'none' })
      setAlbum((prev) => (prev ? { ...prev, release: null } : prev))
      onRelease(albumId, { release_source: null, release_track_count: null, missing_count: null })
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
            {album.release.origin === 'hand' && (
              <button type="button" disabled={unlinking} onClick={unlink} className={BUTTON_SECONDARY}>
                Unlink
              </button>
            )}
          </>
        ) : (
          <>
            <span className="text-muted">No Release linked</span>
            <FindRelease album={album} onLinked={showLinked} />
          </>
        )}
      </div>
      {unlinkError && <p className="text-sm text-danger">{unlinkError}</p>}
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
        <GatherPanel albumId={albumId} onMoved={() => setVersion((v) => v + 1)} onClose={() => setGathering(false)} />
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
              <tr key={t.id} className="border-t border-line align-top">
                <td className="w-7 py-0.5">
                  <button
                    type="button"
                    aria-label={`Play ${t.title ?? 'this track'}`}
                    title="Play"
                    aria-pressed={playingId === t.id}
                    onClick={() => onPlay(t)}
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
                  {t.title != null ? <span>{t.title}</span> : <span className="text-muted italic">no title</span>}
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
