import type { PendingImport } from './api'
import { CoverArt } from './CoverArt'
import { displayName, incomingState, isNoMatchFound } from './incomingOrder'
import { matchingStepText } from './matchingStep'

/** What a row's status dot shows: the Incoming track state, with No match found split out of
 * awaiting review since it needs a search or manual entry rather than a quick look. */
type RowStatus = 'error' | 'no_match' | 'awaiting_review' | 'matching'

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

const STATUS_DOT: Record<RowStatus, string> = {
  error: 'bg-danger',
  no_match: 'bg-warning',
  awaiting_review: 'bg-accent',
  matching: 'bg-muted',
}

type Props = {
  tracks: PendingImport[]
  selectedId: string | null
  /** Selected Candidate index per Incoming track id (0 when absent); its cover is the thumbnail. */
  selectedCandidate: Record<string, number>
  onSelect: (id: string) => void
}

/** Compact list of Incoming tracks, already ordered by `orderIncoming`. */
export function IncomingList({ tracks, selectedId, selectedCandidate, onSelect }: Props) {
  if (tracks.length === 0) {
    return <p className="text-sm text-muted">No incoming tracks.</p>
  }
  return (
    <ul className="divide-y divide-line overflow-hidden rounded border border-line ">
      {tracks.map((track) => {
        const top = track.candidates[0]
        const title = top?.title ?? track.existing_tags.title ?? displayName(track)
        const artist = top?.artist ?? track.existing_tags.artist
        const cover = track.candidates[selectedCandidate[track.id] ?? 0]?.cover_url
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
                <span className="block truncate text-sm">{title}</span>
                <span className="flex items-center gap-1.5 text-xs text-muted">
                  <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${STATUS_DOT[status]}`} />
                  {/* Only the artist truncates, so a long one can't push the status out of view. */}
                  {artist && <span className="truncate">{artist}</span>}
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
