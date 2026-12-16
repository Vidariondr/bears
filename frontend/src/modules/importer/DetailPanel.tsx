import { useCallback, useState } from 'react'
import type { CoverArtMode, PendingImport } from './api'
import { DetailBand, type BandSlots } from './DetailBand'
import { incomingState } from './incomingOrder'
import { ErrorPanel } from './ErrorPanel'
import { matchingStepText } from './matchingStep'
import { ReviewPanel } from './ReviewPanel'

type Props = {
  track: PendingImport
  selectedCandidate: number
  coverArtMode: CoverArtMode
  onSelectCandidate: (index: number) => void
  onTrackUpdated: (track: PendingImport) => void
  /** Accepted or rejected; `warning` is something the user should still hear about. */
  onHandled: (warning?: string | null) => void
}

/** Everything about the selected Incoming track: the header band, then a body per state. */
export function DetailPanel({
  track,
  selectedCandidate,
  coverArtMode,
  onSelectCandidate, onTrackUpdated, onHandled }: Props) {
  const state = incomingState(track)
  const [band, setBand] = useState<HTMLElement | null>(null)
  const [actions, setActions] = useState<HTMLElement | null>(null)
  const [notices, setNotices] = useState<HTMLElement | null>(null)
  const revealNotices = useCallback(() => {
    if (!band || !notices) return
    // Negative when the notices' top is hidden under the stuck band: scroll up just that far.
    const hidden = notices.getBoundingClientRect().top - band.getBoundingClientRect().bottom
    if (hidden < 0) window.scrollBy({ top: hidden, behavior: 'smooth' })
  }, [band, notices])
  const slots: BandSlots = { actions, notices, revealNotices }
  return (
    // No overflow-hidden here: it would stop the band from sticking.
    <div className="min-w-0 rounded border border-line">
      <DetailBand
        track={track}
        candidateIndex={selectedCandidate}
        coverArtMode={coverArtMode}
        showCoverCaption={state === 'awaiting_review'}
        onTrackUpdated={onTrackUpdated}
        onSlots={{ band: setBand, actions: setActions, notices: setNotices }}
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
