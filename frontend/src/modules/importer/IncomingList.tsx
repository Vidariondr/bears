import { chosenCoverUrl, type PendingImport } from './api'
import { selectedCandidate } from './candidateSelection'
import { CoverArt } from '../../shared/CoverArt'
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
  tracks: PendingImport[]
  selectedId: string | null
  /** The picked Candidate's id per Incoming track id (the first when absent); the row shows its
   * cover. */
  pickedCandidate: Record<string, string>
  onSelect: (id: string) => void
}

/** Compact list of Incoming tracks, already ordered by `orderIncoming`. */
export function IncomingList({ tracks, selectedId, pickedCandidate, onSelect }: Props) {
  if (tracks.length === 0) {
    return <p className="text-sm text-muted">No incoming tracks.</p>
  }
  return (
    <ul className="divide-y divide-line overflow-hidden rounded border border-line ">
      {tracks.map((track) => {
        // Title and artist are the file's own (its tags, else its cleaned filename), so picking a Candidate
        // never renames the row; the thumbnail is the Chosen cover when there is one, else the
        // selected Candidate's cover.
        const selectedMatch = selectedCandidate(track.candidates, pickedCandidate[track.id])
        const title = String(track.existing_tags.title ?? filenameTitle(track))
        const artist = track.existing_tags.artist != null ? String(track.existing_tags.artist) : null
        const cover = track.chosen_cover ? chosenCoverUrl(track.id, track.updated_at) : selectedMatch?.cover_url
        const status = rowStatus(track)
        const statusText = status === 'matching' ? matchingStepText(track) : STATUS_LABEL[status]
        const selected = track.id === selectedId
        return (
          <li key={track.id}>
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
      })}
    </ul>
  )
}
