import { useEffect, useState } from 'react'
import { pendingCoverUrl, type PendingImport, type TrackCandidate } from './api'
import { CoverArt } from './CoverArt'

// Candidate source -> where its cover comes from, as the caption names it.
const COVER_SOURCE_LABELS: Record<string, string> = {
  itunes: 'iTunes',
  deezer: 'Deezer',
  musicbrainz: 'Cover Art Archive',
  'acoustid+musicbrainz': 'Cover Art Archive',
}

type CoverOutcome = {
  /** The image Accept will leave the file with, if any. */
  url: string | null
  /** Where that image comes from, e.g. "Embedded" or "From iTunes". */
  source: string
  /** What Accept does with it, e.g. "kept" or "will embed"; null when there's no cover. */
  action: string | null
}

/** The cover Accept will produce in embedded Cover art mode (GLOSSARY.md): the file's own
 * Embedded cover is kept; without one, the selected Candidate's cover is embedded. */
function coverOutcome(track: PendingImport, candidate: TrackCandidate | undefined): CoverOutcome {
  if (track.has_embedded_cover) {
    return { url: pendingCoverUrl(track.id), source: 'Embedded', action: 'kept' }
  }
  if (candidate?.cover_url) {
    const label = COVER_SOURCE_LABELS[candidate.source] ?? candidate.source
    return { url: candidate.cover_url, source: `From ${label}`, action: 'will embed' }
  }
  return { url: null, source: 'No cover', action: null }
}

/**
 * The cover Accept will produce, plus a caption giving its source, its resolution (the loaded
 * image's natural size) and what Accept does with it, e.g. "Embedded · 1000×1000 · kept".
 */
export function useCoverPreview(track: PendingImport, candidate: TrackCandidate | undefined) {
  const outcome = coverOutcome(track, candidate)
  const [measured, setMeasured] = useState<{ url: string; size: string } | null>(null)
  const [brokenUrl, setBrokenUrl] = useState<string | null>(null)
  useEffect(() => setBrokenUrl(null), [outcome.url])

  const url = outcome.url
  const broken = url !== null && brokenUrl === url
  // Only a size measured for the image now shown.
  const resolution = measured && measured.url === url ? measured.size : null
  const caption = (
    broken ? [outcome.source, "couldn't load the image"] : [outcome.source, resolution, outcome.action]
  )
    .filter(Boolean)
    .join(' · ')

  const image = (
    <CoverArt
      url={url}
      onLoad={(width, height) => url && setMeasured({ url, size: `${width}×${height}` })}
      onBroken={() => setBrokenUrl(url)}
    />
  )
  return { image, caption }
}
