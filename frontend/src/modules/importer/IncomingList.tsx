import { chosenCoverUrl, type PendingImport } from './api'
import { selectedCandidate } from './candidateSelection'
import { CoverArt } from '../../shared/CoverArt'
import { albumHeading, type IncomingGroups } from './incomingGroups'
import { BUTTON_PRIMARY } from './tagFields'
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
  /** The single tracks ticked for grouping by hand (`pickedSingles`). */
  picked: string[]
  onTick: (id: string, ticked: boolean) => void
  /** Review as an album: group the picked single tracks; true while that runs. */
  onReviewAsAlbum: () => void
  grouping: boolean
}

/** Why a requested file's tick box is disabled. */
const REQUESTED_TICK = 'This file was requested: it already knows where it goes, so it can’t join an album.'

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
  picked,
  onTick,
  onReviewAsAlbum,
  grouping,
}: Props) {
  if (groups.shown.length === 0) {
    return <p className="text-sm text-muted">No incoming tracks.</p>
  }
  const rows = (tracks: PendingImport[], select: (id: string) => void, tickable = false) => (
    <ul className="divide-y divide-line">
      {tracks.map((track) => (
        <IncomingRow
          key={track.id}
          track={track}
          selected={track.id === selectedId}
          pickedCandidate={pickedCandidate}
          onSelect={select}
          tick={tickable ? { ticked: picked.includes(track.id), onTick } : undefined}
        />
      ))}
    </ul>
  )
  return (
    <div data-incoming-list="" className="space-y-3">
      {groups.albums.map((album) => {
        const heading = albumHeading(album)
        return (
        <div
          key={album.id}
          role="group"
          data-incoming-album={album.folder ?? ''}
          data-grouped-by-hand={album.folder ? undefined : ''}
          aria-label={`Incoming album ${heading.name}`}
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
            <span className="block truncate text-sm font-semibold text-fg" title={album.folder ?? heading.name}>
              {heading.name}
            </span>
            <span className="block truncate text-xs text-muted">
              {heading.where} · {album.members.length} files
            </span>
          </button>
          {rows(album.members, (id) => onSelectMember(album.id, id))}
        </div>
        )
      })}
      {groups.singles.length > 0 && (
        <div role="group" data-single-tracks="" aria-label="Single tracks" className="overflow-hidden rounded border border-line">
          <div className="border-b border-line bg-fg/5 px-2 py-1.5 text-xs font-semibold text-muted">
            Single tracks
          </div>
          {picked.length >= 2 && (
            <div
              role="status"
              data-picked-bar=""
              className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-accent/10 px-2 py-1.5 text-sm"
            >
              <span>{picked.length} picked</span>
              <button type="button" disabled={grouping} onClick={onReviewAsAlbum} className={BUTTON_PRIMARY}>
                {grouping ? 'Grouping…' : 'Review as an album'}
              </button>
            </div>
          )}
          {rows(groups.singles, onSelect, true)}
        </div>
      )}
    </div>
  )
}

type RowProps = {
  track: PendingImport
  selected: boolean
  pickedCandidate: Record<string, string>
  onSelect: (id: string) => void
  /** Single tracks only: the tick box for grouping by hand. */
  tick?: { ticked: boolean; onTick: (id: string, ticked: boolean) => void }
}

function IncomingRow({ track, selected, pickedCandidate, onSelect, tick }: RowProps) {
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
    <li className="flex items-stretch">
      {tick && (
        <label
          className="flex shrink-0 items-center pl-2"
          title={track.requested ? REQUESTED_TICK : `Pick ${title} to review as an album`}
        >
          <input
            type="checkbox"
            data-pick=""
            checked={tick.ticked && !track.requested}
            disabled={track.requested}
            onChange={(e) => tick.onTick(track.id, e.target.checked)}
            aria-label={track.requested ? REQUESTED_TICK : `Pick ${title}`}
            className="accent-accent disabled:opacity-50"
          />
        </label>
      )}
      <button
        type="button"
        onClick={() => onSelect(track.id)}
        aria-current={selected ? 'true' : undefined}
        className={`flex min-w-0 flex-1 items-center gap-2 px-2 py-1.5 text-left focus-visible:-outline-offset-2 ${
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
