import { ChangeCover as ChangeCoverModal } from '../../shared/ChangeCover'
import { coverSourceLabel, IN_THE_ALBUM_FOLDER, INSIDE_THE_FILE } from '../../shared/covers'
import { TILE, type Tile } from '../../shared/CoverTile'
import {
  chooseCover,
  clearChosenCover,
  pendingCoverUrl,
  searchCovers,
  uploadChosenCover,
  type CoverPick,
  type PendingImport,
  type TagsOverride,
} from './api'

type Props = {
  track: PendingImport
  /** The selected Candidate's id, whose album's Folder cover gets a tile. */
  candidateId: string | null
  /** URL of the Folder cover in the album folder Accept will use, or null when it has none. */
  folderCover: string | null
  /** The manual-edit form's live tags (they can change that album folder), null when closed. */
  tagsOverride: TagsOverride | null
  /** A pick or "Use default" changed the Chosen cover; the page swaps in the updated track. */
  onTrackUpdated: (track: PendingImport) => void
}

function tilesFor(
  track: PendingImport,
  candidateId: string | null,
  folderCover: string | null,
  tagsOverride: TagsOverride | null,
): Tile<CoverPick>[] {
  const selected = track.candidates.find((c) => c.id === candidateId)
  const chosen = track.chosen_cover
  const tiles: Tile<CoverPick>[] = [
    {
      key: 'embedded',
      label: INSIDE_THE_FILE,
      url: track.has_embedded_cover ? pendingCoverUrl(track.id) : null,
      pick: track.has_embedded_cover ? { kind: 'embedded' } : null,
      emptyText: 'None in this file',
      chosen: chosen?.source === 'embedded',
    },
    {
      key: 'folder',
      label: IN_THE_ALBUM_FOLDER,
      url: folderCover,
      pick:
        folderCover && candidateId !== null
          ? { kind: 'folder', candidate_id: candidateId, tags_override: tagsOverride }
          : null,
      emptyText: selected?.fits_existing_album ? 'None in this album' : 'New album',
      chosen: chosen?.source === 'folder',
    },
  ]
  // A search can bring back the same cover more than once; one tile each.
  const seen = new Set<string>()
  track.candidates.forEach((candidate) => {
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

/** The cover search's starting query: the selected Candidate's album artist and album. */
function coverSearchQuery(track: PendingImport, candidateId: string | null): string {
  const selected = track.candidates.find((c) => c.id === candidateId)
  return [selected?.album_artist ?? selected?.artist, selected?.album].filter(Boolean).join(' ')
}

/**
 * The importer's Change cover: one tile per cover the user can pick (the file's Embedded cover,
 * the album's Folder cover, every Candidate's cover), "Use default", and the shared upload, link
 * and cover search. Picking one makes it the Chosen cover; the server downloads and checks it
 * there and then, so a bad image fails here rather than at Accept.
 */
export function ChangeCover({ track, candidateId, folderCover, tagsOverride, onTrackUpdated }: Props) {
  const query = coverSearchQuery(track, candidateId)
  return (
    <ChangeCoverModal<CoverPick>
      tiles={tilesFor(track, candidateId, folderCover, tagsOverride)}
      extraTiles={(run, busyKey) => (
        <li>
          <button
            type="button"
            disabled={busyKey !== null}
            aria-pressed={!track.chosen_cover}
            onClick={() => run('default', async () => onTrackUpdated(await clearChosenCover(track.id)))}
            className={`${TILE} items-center justify-center text-center`}
          >
            <span className="text-sm font-semibold">{busyKey === 'default' ? 'Resetting…' : 'Use default'}</span>
            <span className="text-xs text-muted">Keep the current cover, or fill in a missing one</span>
          </button>
        </li>
      )}
      searchQuery={query}
      searchKey={`${track.id}:${query}`}
      search={searchCovers}
      chosenUrl={track.chosen_cover?.url ?? null}
      apply={async (pick) => onTrackUpdated(await chooseCover(track.id, pick))}
      upload={async (file) => onTrackUpdated(await uploadChosenCover(track.id, file))}
    />
  )
}
