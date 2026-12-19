import type { TrackCandidate } from './api'

/** The Candidate the user picked, by id, so it stays picked however the list grows or re-sorts;
 * the first one until they pick, or once the picked one is no longer in the list. */
export function selectedCandidate(candidates: TrackCandidate[], pickedId: string | undefined): TrackCandidate | undefined {
  return candidates.find((c) => c.id === pickedId) ?? candidates[0]
}
