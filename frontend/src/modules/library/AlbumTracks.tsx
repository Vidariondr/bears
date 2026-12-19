import { useEffect, useState } from 'react'
import { getAlbum, type AlbumDetail } from './api'
import { BUTTON_SECONDARY } from '../../shared/controls'
import { ArtistNames } from './ArtistNames'
import { GatherPanel } from './GatherPanel'
import { trackLength } from './scanText'

type Props = {
  albumId: number
  onArtist: (name: string) => void
}

/** An album row expanded in place: the Scattered note (with Gather) and the tracklist. */
export function AlbumTracks({ albumId, onArtist }: Props) {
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
  }, [albumId, version])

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
            <tr key={t.id} className="border-t border-line align-top">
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
          ))}
        </tbody>
      </table>
    </div>
  )
}
