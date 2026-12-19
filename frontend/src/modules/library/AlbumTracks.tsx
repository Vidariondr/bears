import { useEffect, useState } from 'react'
import { ChangeCover } from '../../shared/ChangeCover'
import { BUTTON_SECONDARY } from '../../shared/controls'
import { getCoverArtMode, type CoverArtMode, type LinkPick } from '../../shared/covers'
import { errorDetail } from '../../shared/errorDetail'
import {
  changeAlbumCover,
  getAlbum,
  searchCovers,
  undoEdit,
  uploadAlbumCover,
  type AlbumDetail,
  type EditDone,
} from './api'
import { ArtistNames } from './ArtistNames'
import { coverChangeNote } from './coverNote'
import { trackLength } from './scanText'

type Props = {
  albumId: number
  onArtist: (name: string) => void
  /** The album's cover changed (or a change was undone): the table reloads its image. */
  onCoverChanged: () => void
}

/** The last Change cover on this album, offering its Undo until that's done. */
type CoverEdit = { editId: number; undone: boolean; error: string | null }

/** An album row expanded in place: its actions (Change cover), the Scattered note and the
 * tracklist. */
export function AlbumTracks({ albumId, onArtist, onCoverChanged }: Props) {
  const [album, setAlbum] = useState<AlbumDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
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

  async function coverChanged(done: EditDone) {
    setCoverEdit({ editId: done.edit_id, undone: false, error: null })
    onCoverChanged()
    setAlbum(await getAlbum(albumId))
  }

  async function undoCover(editId: number) {
    try {
      await undoEdit(editId)
      setCoverEdit({ editId, undone: true, error: null })
      onCoverChanged()
      setAlbum(await getAlbum(albumId))
    } catch (err) {
      setCoverEdit({ editId, undone: false, error: errorDetail(err) })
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
  }, [albumId])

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
              <button type="button" onClick={() => undoCover(coverEdit.editId)} className={BUTTON_SECONDARY}>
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
        </div>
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
