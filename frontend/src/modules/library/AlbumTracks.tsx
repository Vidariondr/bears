import { useEffect, useState } from 'react'
import { ChangeCover } from '../../shared/ChangeCover'
import { getCoverArtMode, type CoverArtMode, type LinkPick } from '../../shared/covers'
import { errorDetail } from '../../shared/errorDetail'
import { BUTTON_SECONDARY } from '../../shared/controls'
import {
  changeAlbumCover,
  getAlbum,
  searchCovers,
  undoEdit,
  uploadAlbumCover,
  type AlbumDetail,
  type EditDone,
  type LibraryTrack,
} from './api'
import { ArtistNames } from './ArtistNames'
import { coverChangeNote } from './coverNote'
import { GatherPanel } from './GatherPanel'
import { trackLength } from './scanText'

type Props = {
  albumId: number
  onArtist: (name: string) => void
  /** The track in the preview player, if any. */
  playingId: number | null
  onPlay: (track: LibraryTrack) => void
  /** The album's cover changed (or a change was undone): the table reloads its image. */
  onCoverChanged: () => void
}

/** The last Change cover on this album, offering its Undo until that's done. */
type CoverEdit = { entryId: number; undone: boolean; error: string | null }

/** An album row expanded in place: the Scattered note (with Gather) and the tracklist. */
export function AlbumTracks({ albumId, onArtist, playingId, onPlay , onCoverChanged }: Props) {
  const [album, setAlbum] = useState<AlbumDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [gathering, setGathering] = useState(false)
  const [version, setVersion] = useState(0)
  const [mode, setMode] = useState<CoverArtMode>('embedded')
  const [coverEdit, setCoverEdit] = useState<CoverEdit | null>(null)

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
      <div className="flex flex-wrap items-center gap-2 text-sm">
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
          ))}
        </tbody>
      </table>
    </div>
  )
}
