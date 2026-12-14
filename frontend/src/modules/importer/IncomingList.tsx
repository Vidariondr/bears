import type { PendingImport } from './api'
import { CoverArt } from './CoverArt'
import { displayName, incomingState, type IncomingState } from './incomingOrder'
import { matchingStepText } from './matchingStep'

const STATE_LABEL: Record<IncomingState, string> = {
  error: 'Error',
  awaiting_review: 'Awaiting review',
  matching: 'Matching…',
}

const STATE_CLASS: Record<IncomingState, string> = {
  error: 'text-danger',
  awaiting_review: 'text-fg',
  matching: 'text-muted',
}

function stateText(track: PendingImport): string {
  const state = incomingState(track)
  return state === 'matching' ? matchingStepText(track) : STATE_LABEL[state]
}

type Props = {
  tracks: PendingImport[]
  selectedId: string | null
  onSelect: (id: string) => void
}

/** Compact list of Incoming tracks, already ordered by `orderIncoming`. */
export function IncomingList({ tracks, selectedId, onSelect }: Props) {
  if (tracks.length === 0) {
    return <p className="text-sm text-muted">No incoming tracks.</p>
  }
  return (
    <ul className="divide-y divide-line overflow-hidden rounded border border-line ">
      {tracks.map((track) => {
        const top = track.candidates[0]
        const title = top?.title ?? track.existing_tags.title ?? displayName(track)
        const artist = top?.artist ?? track.existing_tags.artist
        const state = incomingState(track)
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
              <CoverArt url={top?.cover_url} size="sm" />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm">{title}</span>
                <span className="block truncate text-xs text-muted">
                  {artist ? `${artist} · ` : ''}
                  <span className={STATE_CLASS[state]}>{stateText(track)}</span>
                </span>
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}
