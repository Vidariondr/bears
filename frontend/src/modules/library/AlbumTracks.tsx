import { useEffect, useState } from 'react'
import { BUTTON_SECONDARY } from '../../shared/controls'
import { getAlbum, type AlbumDetail, type PlayableTrack } from './api'
import { ArtistNames } from './ArtistNames'
import { GatherPanel } from './GatherPanel'
import { trackLength } from './scanText'

type Props = {
  albumId: number
  onArtist: (name: string) => void
  /** The track in the preview player, if any. */
  playingId: number | null
  onPlay: (track: PlayableTrack) => void
  /** Open the track modal. */
  onOpen: (trackId: number) => void
  /** Bumped when an edit elsewhere on the page may have changed this album. */
  refresh: number
}

/** An album row expanded in place: the Scattered note (with Gather) and the tracklist; a
 * track row opens the track modal. */
export function AlbumTracks({ albumId, onArtist, playingId, onPlay, onOpen, refresh }: Props) {
  const [album, setAlbum] = useState<AlbumDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [gathering, setGathering] = useState(false)
  const [version, setVersion] = useState(0)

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
  }, [albumId, version, refresh])

  if (error) return <p className="text-sm text-danger">{error}</p>
  if (!album) return <p className="text-sm text-muted">Loading tracks…</p>

  const folders = album.scattered_folders
  const multiDisc = album.tracks.some((t) => t.disc != null && t.disc > 1)
  return (
    <div className="space-y-2">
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
          {album.tracks.map((t) => (
            <tr key={t.id} onClick={() => onOpen(t.id)} className="cursor-pointer border-t border-line align-top hover:bg-fg/5">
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
          ))}
        </tbody>
      </table>
    </div>
  )
}
