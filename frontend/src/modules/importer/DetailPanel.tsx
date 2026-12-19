import { useCallback, useState } from 'react'
import type { CoverArtMode, PendingImport, TagsOverride } from './api'
import { DetailBand, type BandSlots } from './DetailBand'
import { incomingState } from './incomingOrder'
import { ErrorPanel } from './ErrorPanel'
import { matchingStepText } from './matchingStep'
import { ReviewPanel } from './ReviewPanel'
import { useLibraryTarget } from './useLibraryTarget'

type Props = {
  track: PendingImport
  /** The selected Candidate's id; null without Candidates. */
  selectedCandidate: string | null
  coverArtMode: CoverArtMode
  onSelectCandidate: (id: string) => void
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
  // Where Accept would put the track, following the manual-edit form while it's open: the band's
  // cover preview and the "already in your library" warning both need it.
  const [tagsOverride, setTagsOverride] = useState<TagsOverride | null>(null)
  const reviewable = state === 'awaiting_review' && track.candidates.length > 0
  const libraryTarget = useLibraryTarget(track.id, reviewable ? selectedCandidate : null, tagsOverride)
  return (
    // No overflow-hidden here: it would stop the band from sticking.
    <div className="min-w-0 rounded border border-line">
      <DetailBand
        track={track}
        candidateId={selectedCandidate}
        coverArtMode={coverArtMode}
        libraryTarget={libraryTarget.current ? libraryTarget.target : null}
        tagsOverride={tagsOverride}
        showCoverCaption={state === 'awaiting_review'}
        onTrackUpdated={onTrackUpdated}
        onSlots={{ band: setBand, actions: setActions, notices: setNotices }}
      />

      <div className="p-3">
        {state === 'awaiting_review' && (
          <ReviewPanel
            track={track}
            slots={slots}
            selectedId={selectedCandidate}
            onSelectCandidate={onSelectCandidate}
            onTrackUpdated={onTrackUpdated}
            onHandled={onHandled}
            target={libraryTarget.target}
            tagsOverride={tagsOverride}
            onTagsOverride={setTagsOverride}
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
