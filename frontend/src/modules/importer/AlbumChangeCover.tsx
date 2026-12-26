import { ChangeCover as ChangeCoverModal } from '../../shared/ChangeCover'
import { coverSourceLabel, IN_THE_ALBUM_FOLDER, IN_THE_DROPPED_FOLDER, INSIDE_THE_FILE } from '../../shared/covers'
import { TILE, type Tile } from '../../shared/CoverTile'
import {
  chooseAlbumCover,
  clearAlbumCover,
  searchCovers,
  uploadAlbumCover,
  type AlbumCoverPick,
  type IncomingAlbumDetail,
} from './api'

type Props = {
  album: IncomingAlbumDetail
  /** A pick or "Use default" changed the album's Chosen cover; the panel swaps in the answer. */
  onAlbumUpdated: (album: IncomingAlbumDetail) => void
}

function tilesFor(album: IncomingAlbumDetail): Tile<AlbumCoverPick>[] {
  const cover = album.cover
  const chosen = cover?.chosen
  const tiles: Tile<AlbumCoverPick>[] = [
    {
      key: 'dropped',
      label: IN_THE_DROPPED_FOLDER,
      url: cover?.dropped_url ?? null,
      pick: cover?.dropped_url ? { kind: 'dropped' } : null,
      emptyText: album.folder ? 'No cover image there' : 'Grouped by hand',
      chosen: chosen?.source === 'dropped',
    },
    {
      key: 'embedded',
      label: INSIDE_THE_FILE,
      url: cover?.embedded_url ?? null,
      pick: cover?.embedded_url ? { kind: 'embedded' } : null,
      emptyText: 'None in these files',
      chosen: chosen?.source === 'embedded',
    },
    {
      key: 'folder',
      label: IN_THE_ALBUM_FOLDER,
      url: cover?.folder_url ?? null,
      pick: cover?.folder_url ? { kind: 'folder' } : null,
      emptyText: 'None in your Library',
      chosen: chosen?.source === 'folder',
    },
  ]
  const seen = new Set<string>()
  album.candidates.forEach((candidate) => {
    if (!candidate.cover_url || seen.has(candidate.cover_url)) return
    seen.add(candidate.cover_url)
    tiles.push({
      key: `candidate-${candidate.id}`,
      label: coverSourceLabel(candidate.source),
      detail: candidate.album,
      url: candidate.cover_url,
      pick: { kind: 'candidate', candidate_id: candidate.id },
      chosen: !!chosen?.url && chosen.url === candidate.cover_url,
    })
  })
  return tiles
}

/**
 * Change cover for an Incoming album: today's modal, with the dropped folder's image, the first
 * file's Embedded cover, the Library album's Folder cover and every album Candidate's cover as
 * tiles. The pick becomes the cover Accept album gives every file.
 */
export function AlbumChangeCover({ album, onAlbumUpdated }: Props) {
  const query = [album.album_artist, album.album].filter(Boolean).join(' ')
  return (
    <ChangeCoverModal<AlbumCoverPick>
      tiles={tilesFor(album)}
      extraTiles={(run, busyKey) => (
        <li>
          <button
            type="button"
            disabled={busyKey !== null}
            aria-pressed={!album.cover?.chosen}
            onClick={() => run('default', async () => onAlbumUpdated(await clearAlbumCover(album.id)))}
            className={`${TILE} items-center justify-center text-center`}
          >
            <span className="text-sm font-semibold">{busyKey === 'default' ? 'Resetting…' : 'Use default'}</span>
            <span className="text-xs text-muted">The folder's cover, else the Release's, else the files'</span>
          </button>
        </li>
      )}
      searchQuery={query}
      searchKey={`${album.id}:${query}`}
      search={searchCovers}
      chosenUrl={album.cover?.chosen?.url ?? null}
      apply={async (pick) => onAlbumUpdated(await chooseAlbumCover(album.id, pick))}
      upload={async (file) => onAlbumUpdated(await uploadAlbumCover(album.id, file))}
    />
  )
}
