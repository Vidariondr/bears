import { useState } from 'react'
import { folderCoverUrl, pendingCoverUrl, type CoverArtMode, type PendingImport, type TrackCandidate } from './api'
import { CoverArt } from './CoverArt'

// Candidate source -> where its cover comes from, as the caption names it.
const COVER_SOURCE_LABELS: Record<string, string> = {
  itunes: 'iTunes',
  deezer: 'Deezer',
  musicbrainz: 'Cover Art Archive',
  'acoustid+musicbrainz': 'Cover Art Archive',
}

type CoverOutcome = {
  /** The image Accept will leave the track with, if any. */
  url: string | null
  /** Where that image comes from, e.g. "Embedded" or "From iTunes". */
  source: string
  /** What Accept does, e.g. ["kept"] or ["will be the folder cover", "embedded will be cleared"]. */
  actions: string[]
}

function candidateCover(candidate: TrackCandidate | undefined) {
  if (!candidate?.cover_url) return null
  const label = COVER_SOURCE_LABELS[candidate.source] ?? candidate.source
  return { url: candidate.cover_url, source: `From ${label}` }
}

/** Embedded Cover art mode (GLOSSARY.md): the file's own Embedded cover is kept; without one, the
 * selected Candidate's cover is embedded. A Folder cover is never touched, but Navidrome shows it
 * before any Embedded cover, so the caption says so. */
function embeddedOutcome(track: PendingImport, candidate: TrackCandidate | undefined): CoverOutcome {
  const shadowed = candidate?.folder_cover ? ['Navidrome will show the folder cover'] : []
  if (track.has_embedded_cover) {
    return { url: pendingCoverUrl(track.id), source: 'Embedded', actions: ['kept', ...shadowed] }
  }
  const fromCandidate = candidateCover(candidate)
  if (fromCandidate) return { ...fromCandidate, actions: ['will embed', ...shadowed] }
  return { url: null, source: 'No cover', actions: shadowed }
}

/** File Cover art mode: the album's Folder cover is kept; without one, `cover.<ext>` is written
 * from the Candidate's cover, else from the Embedded cover. Embedded pictures are then cleared. */
function fileOutcome(track: PendingImport, candidateIndex: number): CoverOutcome {
  const candidate = track.candidates[candidateIndex]
  const cleared = track.has_embedded_cover ? ['embedded will be cleared'] : []
  if (candidate?.folder_cover) {
    return {
      url: folderCoverUrl(track.id, candidateIndex),
      source: 'Folder cover',
      actions: ['already in album', ...cleared],
    }
  }
  const fromCandidate = candidateCover(candidate)
  if (fromCandidate) return { ...fromCandidate, actions: ['will be the folder cover', ...cleared] }
  if (track.has_embedded_cover) {
    return { url: pendingCoverUrl(track.id), source: 'Embedded', actions: ['moves to the folder cover'] }
  }
  return { url: null, source: 'No cover', actions: [] }
}

/**
 * The cover Accept will produce, plus a caption giving its source, its resolution (the loaded
 * image's natural size) and what Accept does with it, e.g. "Embedded · 1000×1000 · kept" or
 * "Folder cover · 600×600 · already in album · embedded will be cleared".
 */
export function useCoverPreview(track: PendingImport, candidateIndex: number, mode: CoverArtMode) {
  const outcome =
    mode === 'file' ? fileOutcome(track, candidateIndex) : embeddedOutcome(track, track.candidates[candidateIndex])
  const [measured, setMeasured] = useState<{ url: string; size: string } | null>(null)
  const [brokenUrl, setBrokenUrl] = useState<string | null>(null)

  const url = outcome.url
  const broken = url !== null && brokenUrl === url
  // Only a size measured for the image now shown.
  const resolution = measured && measured.url === url ? measured.size : null
  const caption = (
    broken ? [outcome.source, "couldn't load the image"] : [outcome.source, resolution, ...outcome.actions]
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
