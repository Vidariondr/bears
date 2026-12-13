import type { PendingImport } from './api'

const STEP_TEXT: Record<string, string> = {
  fingerprinting: 'Fingerprinting…',
  acoustid_lookup: 'Looking up AcoustID…',
  musicbrainz_lookup: 'Looking up MusicBrainz…',
  itunes_search: 'Searching iTunes…',
  deezer_search: 'Searching Deezer…',
}

/** Text for the matching step an Incoming track is on; generic "Matching…" before the first step. */
export function matchingStepText(track: PendingImport): string {
  const step = track.matching_step
  return (step && STEP_TEXT[step]) || 'Matching…'
}
