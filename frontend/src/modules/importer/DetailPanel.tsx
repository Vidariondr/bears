import { useState } from 'react'
import type { PendingImport } from './api'
import { DetailBand, type BandSlots } from './DetailBand'
import { incomingState } from './incomingOrder'
import { ErrorPanel } from './ErrorPanel'
import { matchingStepText } from './matchingStep'
import { ReviewPanel } from './ReviewPanel'

type Props = {
  track: PendingImport
  selectedCandidate: number
  onSelectCandidate: (index: number) => void
  onTrackUpdated: (track: PendingImport) => void
  onHandled: () => void
}

/** Everything about the selected Incoming track: the header band, then a body per state. */
export function DetailPanel({ track, selectedCandidate, onSelectCandidate, onTrackUpdated, onHandled }: Props) {
  const state = incomingState(track)
  const [actions, setActions] = useState<HTMLElement | null>(null)
  const [notices, setNotices] = useState<HTMLElement | null>(null)
  const slots: BandSlots = { actions, notices }
  return (
    // No overflow-hidden here: it would stop the band from sticking.
    <div className="min-w-0 rounded border border-line">
      <DetailBand
        track={track}
        coverUrl={track.candidates[selectedCandidate]?.cover_url}
        onSlots={{ actions: setActions, notices: setNotices }}
      />

      <div className="p-3">
        {state === 'awaiting_review' && (
          <ReviewPanel
            track={track}
            slots={slots}
            selectedIndex={selectedCandidate}
            onSelectCandidate={onSelectCandidate}
            onTrackUpdated={onTrackUpdated}
            onHandled={onHandled}
          />
        )}

        {state === 'error' && (
          <ErrorPanel track={track} slots={slots} onTrackUpdated={onTrackUpdated} onHandled={onHandled} />
        )}

        {state === 'matching' && <p className="text-sm text-muted">{matchingStepText(track)}</p>}
      </div>
    </div>
  )
}
