import { chosenCoverUrl, type PendingImport } from './api'
import { selectedCandidate } from './candidateSelection'
import { CoverArt } from '../../shared/CoverArt'
import type { IncomingGroups } from './incomingGroups'
import { filenameTitle, incomingState, isNoMatchFound } from './incomingOrder'
import { matchingStepText } from './matchingStep'
import { type RowStatus, StatusGlyph } from './StatusGlyph'

function rowStatus(track: PendingImport): RowStatus {
  const state = incomingState(track)
  return state === 'awaiting_review' && isNoMatchFound(track) ? 'no_match' : state
}

const STATUS_LABEL: Record<RowStatus, string> = {
  error: 'Error',
  no_match: 'No match found',
  awaiting_review: 'Awaiting review',
  matching: 'Matching…',
}

const STATUS_TEXT: Record<RowStatus, string> = {
  error: 'text-danger',
  no_match: 'text-fg',
  awaiting_review: 'text-fg',
  matching: 'text-muted',
}

type Props = {
  groups: IncomingGroups
  selectedId: string | null
  /** The Incoming album whose panel is open (its heading is marked); null for none. */
  selectedAlbumId: string | null
  /** The picked Candidate's id per Incoming track id (the first when absent); the row shows its
   * cover. */
  pickedCandidate: Record<string, string>
  onSelect: (id: string) => void
  /** The heading of an Incoming album was clicked: open its album panel. */
  onSelectAlbum: (id: string) => void
  /** A member's row was clicked: open its album panel with that file shown inline. */
  onSelectMember: (albumId: string, memberId: string) => void
}

/**
 * The Incoming tracks, ordered by `orderIncoming` and split by `groupIncoming`: one box per
 * Incoming album (its folder as the heading, its members always listed), then a Single tracks
 * box with everything else.
 */
export function IncomingList({
  groups,
  selectedId,
  selectedAlbumId,
  pickedCandidate,
  onSelect,
  onSelectAlbum,
  onSelectMember,
}: Props) {
  if (groups.shown.length === 0) {
    return <p className="text-sm text-muted">No incoming tracks.</p>
  }
  const rows = (tracks: PendingImport[], select: (id: string) => void) => (
    <ul className="divide-y divide-line">
      {tracks.map((track) => (
        <IncomingRow
          key={track.id}
          track={track}
          selected={track.id === selectedId}
          pickedCandidate={pickedCandidate}
          onSelect={select}
        />
      ))}
    </ul>
  )
  return (
    <div data-incoming-list="" className="space-y-3">
      {groups.albums.map((album) => (
        <div
          key={album.id}
          role="group"
          data-incoming-album={album.folder ?? ''}
          aria-label={`Incoming album ${folderName(album.folder)}`}
          className="overflow-hidden rounded border border-line"
        >
          <button
            type="button"
            onClick={() => onSelectAlbum(album.id)}
            aria-current={album.id === selectedAlbumId ? 'true' : undefined}
            data-album-heading=""
            className={`block w-full border-b border-line px-2 py-1.5 text-left focus-visible:-outline-offset-2 ${
              album.id === selectedAlbumId
                ? 'bg-fg/10 shadow-[inset_3px_0_0_var(--color-accent)]'
                : 'bg-fg/5 hover:bg-fg/10'
            }`}
          >
            <span className="block truncate text-sm font-semibold text-fg" title={album.folder ?? undefined}>
              {folderName(album.folder)}
            </span>
            <span className="block truncate text-xs text-muted">
              {album.folder ? `${album.folder}/ · ` : ''}
              {album.members.length} files
            </span>
          </button>
          {rows(album.members, (id) => onSelectMember(album.id, id))}
        </div>
      ))}
      {groups.singles.length > 0 && (
        <div role="group" data-single-tracks="" aria-label="Single tracks" className="overflow-hidden rounded border border-line">
          <div className="border-b border-line bg-fg/5 px-2 py-1.5 text-xs font-semibold text-muted">
            Single tracks
          </div>
          {rows(groups.singles, onSelect)}
        </div>
      )}
    </div>
  )
}

/** An Incoming album's heading until it has an album name: its folder's own name. */
function folderName(folder: string | null): string {
  return folder?.split('/').pop() || 'Incoming album'
}

type RowProps = {
  track: PendingImport
  selected: boolean
  pickedCandidate: Record<string, string>
  onSelect: (id: string) => void
}

function IncomingRow({ track, selected, pickedCandidate, onSelect }: RowProps) {
  // Title and artist are the file's own (its tags, else its cleaned filename), so picking a Candidate
  // never renames the row; the thumbnail is the Chosen cover when there is one, else the
  // selected Candidate's cover.
  const selectedMatch = selectedCandidate(track.candidates, pickedCandidate[track.id])
  const title = String(track.existing_tags.title ?? filenameTitle(track))
  const artist = track.existing_tags.artist != null ? String(track.existing_tags.artist) : null
  const cover = track.chosen_cover ? chosenCoverUrl(track.id, track.updated_at) : selectedMatch?.cover_url
  const status = rowStatus(track)
  const statusText = status === 'matching' ? matchingStepText(track) : STATUS_LABEL[status]
  return (
    <li>
      <button
        type="button"
        onClick={() => onSelect(track.id)}
        aria-current={selected ? 'true' : undefined}
        className={`flex w-full items-center gap-2 px-2 py-1.5 text-left focus-visible:-outline-offset-2 ${
          selected
            ? 'bg-fg/10 shadow-[inset_3px_0_0_var(--color-accent)]'
            : 'hover:bg-fg/5'
        }`}
      >
        <CoverArt url={cover} size="sm" />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm" title={title}>{title}</span>
          <span className="flex items-center gap-1.5 text-xs text-muted">
            <span data-status={status} className="flex shrink-0">
              <StatusGlyph status={status} />
            </span>
            {/* Only the artist truncates, so a long one can't push the status out of view. */}
            {artist && <span className="truncate" title={artist}>{artist}</span>}
            {artist && <span aria-hidden="true">·</span>}
            <span className={`shrink-0 ${STATUS_TEXT[status]}`}>{statusText}</span>
          </span>
        </span>
      </button>
    </li>
  )
}
