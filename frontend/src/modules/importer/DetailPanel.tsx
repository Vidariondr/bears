import type { PendingImport } from './api'
import { AudioPlayer } from './AudioPlayer'
import { displayName, incomingState } from './incomingOrder'
import { ReviewPanel } from './ReviewPanel'

type Props = {
  track: PendingImport
  selectedCandidate: number
  onSelectCandidate: (index: number) => void
  onTrackUpdated: (track: PendingImport) => void
  onHandled: () => void
}

/** Everything about the selected Incoming track: header, player, then a body per state. */
export function DetailPanel({ track, selectedCandidate, onSelectCandidate, onTrackUpdated, onHandled }: Props) {
  const state = incomingState(track)
  return (
    <div className="space-y-3 rounded border border-bear-brown-300 p-3">
      <header className="min-w-0">
        <h2 className="truncate font-semibold">{displayName(track)}</h2>
        <p className="truncate text-xs text-bear-brown-300" title={track.source_path}>
          {track.source_path}
        </p>
      </header>

      <AudioPlayer key={track.id} track={track} />

      {state === 'awaiting_review' && (
        <ReviewPanel
          key={track.id}
          track={track}
          selectedIndex={selectedCandidate}
          onSelectCandidate={onSelectCandidate}
          onTrackUpdated={onTrackUpdated}
          onHandled={onHandled}
        />
      )}

      {/* Ticket 04: error state gets Retry/Reject. */}
      {state === 'error' && (
        <p className="text-sm text-red-700 dark:text-red-400">Matching failed: {track.error ?? 'unknown error'}</p>
      )}

      {/* Ticket 03: show the current matching step. */}
      {state === 'matching' && <p className="text-sm text-bear-brown-300">Still matching this Incoming track…</p>}
    </div>
  )
}
