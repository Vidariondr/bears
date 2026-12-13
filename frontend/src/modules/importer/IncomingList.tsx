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
  error: 'text-red-700 dark:text-red-400',
  awaiting_review: 'text-bear-yellow-700 dark:text-bear-yellow-300',
  matching: 'text-bear-brown-300',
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
    return <p className="text-sm text-bear-brown-300">No incoming tracks.</p>
  }
  return (
    <ul className="divide-y divide-bear-brown-100 overflow-hidden rounded border border-bear-brown-300 dark:divide-bear-brown-700">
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
              className={`flex w-full items-center gap-2 px-2 py-1.5 text-left ${
                selected
                  ? 'bg-bear-yellow-100 dark:bg-bear-brown-700'
                  : 'hover:bg-bear-brown-100 dark:hover:bg-bear-brown-700/50'
              }`}
            >
              <CoverArt url={top?.cover_url} size="sm" />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm">{title}</span>
                <span className="block truncate text-xs text-bear-brown-500 dark:text-bear-brown-300">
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
