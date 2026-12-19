import { useState } from 'react'
import { chosenCoverUrl, pendingCoverUrl, type CoverArtMode, type PendingImport, type TrackCandidate } from './api'
import { CoverArt } from '../../shared/CoverArt'

// Candidate source -> where its cover comes from, as the caption names it. Cover tiles and
// captions name the service on purpose (CODING_STANDARDS.md).
const COVER_SOURCE_LABELS: Record<string, string> = {
  itunes: 'iTunes',
  deezer: 'Deezer',
  musicbrainz: 'Cover Art Archive',
  'acoustid+musicbrainz': 'Cover Art Archive',
  coverartarchive: 'Cover Art Archive',
}

// Plain words for where a cover sits; the glossary's Embedded cover and Folder cover.
export const INSIDE_THE_FILE = 'Inside the file'
export const IN_THE_ALBUM_FOLDER = 'In the album folder'

type CoverOutcome = {
  /** The image Accept will leave the track with, if any. */
  url: string | null
  /** Where that image comes from, e.g. "Inside the file" or "From iTunes". */
  source: string
  /** What Accept does, e.g. ["kept"] or ["will be the folder cover", "embedded will be cleared"]. */
  actions: string[]
}

/** How a caption or a Change cover tile names where a cover comes from: a Candidate source
 * ("From iTunes"), or a Chosen cover's "embedded" / "folder" / link source. */
export function coverSourceLabel(source: string): string {
  if (source === 'embedded') return INSIDE_THE_FILE
  if (source === 'folder') return IN_THE_ALBUM_FOLDER
  if (source === 'url') return 'From a link'
  if (source === 'upload') return 'Uploaded'
  return `From ${COVER_SOURCE_LABELS[source] ?? source}`
}

function candidateCover(candidate: TrackCandidate | undefined) {
  if (!candidate?.cover_url) return null
  return { url: candidate.cover_url, source: coverSourceLabel(candidate.source) }
}

/** File mode clears every picture in the file, a back cover or booklet scan included. */
function clearedInFileMode(track: PendingImport): string[] {
  return track.has_embedded_pictures ? ['embedded will be cleared'] : []
}

/** A Chosen cover replaces what's there: the front cover (embedded mode) or the album's Folder
 * cover, for every track in the album (file mode). */
function chosenOutcome(track: PendingImport, folderCover: string | null, mode: CoverArtMode): CoverOutcome | null {
  if (!track.chosen_cover) return null
  const url = chosenCoverUrl(track.id, track.updated_at)
  const source = coverSourceLabel(track.chosen_cover.source)
  if (mode === 'file') {
    const action = folderCover ? 'will replace album cover' : 'will be the folder cover'
    return { url, source, actions: [action, ...clearedInFileMode(track)] }
  }
  const shadowed = folderCover ? ['Navidrome will show the folder cover'] : []
  const action = track.has_embedded_cover ? 'will replace embedded' : 'will embed'
  return { url, source, actions: [action, ...shadowed] }
}

/** Embedded Cover art mode (GLOSSARY.md): the file's own Embedded cover is kept; without one, the
 * selected Candidate's cover is embedded. A Folder cover is never touched, but Navidrome shows it
 * before any Embedded cover, so the caption says so. */
function embeddedOutcome(track: PendingImport, candidate: TrackCandidate | undefined, folderCover: string | null): CoverOutcome {
  const shadowed = folderCover ? ['Navidrome will show the folder cover'] : []
  if (track.has_embedded_cover) {
    return { url: pendingCoverUrl(track.id), source: INSIDE_THE_FILE, actions: ['kept', ...shadowed] }
  }
  const fromCandidate = candidateCover(candidate)
  if (fromCandidate) return { ...fromCandidate, actions: ['will embed', ...shadowed] }
  return { url: null, source: 'No cover', actions: shadowed }
}

/** File Cover art mode: the album's Folder cover is kept; without one, `cover.<ext>` is written
 * from the Candidate's cover, else from the Embedded cover. Embedded pictures are then cleared,
 * but only once the album has a Folder cover (or the file has no picture at all): an Embedded
 * cover that isn't a JPEG or PNG can't move to the folder, so it stays, and so does a lone back
 * cover with nothing to put in the folder. */
function fileOutcome(track: PendingImport, candidate: TrackCandidate | undefined, folderCover: string | null): CoverOutcome {
  if (folderCover) {
    return { url: folderCover, source: IN_THE_ALBUM_FOLDER, actions: ['kept', ...clearedInFileMode(track)] }
  }
  const fromCandidate = candidateCover(candidate)
  if (fromCandidate) {
    return { ...fromCandidate, actions: ['will be the folder cover', ...clearedInFileMode(track)] }
  }
  if (track.has_embedded_cover && track.embedded_cover_is_jpeg_or_png) {
    return { url: pendingCoverUrl(track.id), source: INSIDE_THE_FILE, actions: ['moves to the folder cover'] }
  }
  if (track.has_embedded_cover) {
    return {
      url: pendingCoverUrl(track.id),
      source: INSIDE_THE_FILE,
      actions: ["kept: it isn't a JPEG or PNG, so it can't move to the folder"],
    }
  }
  return { url: null, source: 'No cover', actions: [] }
}

/**
 * The cover Accept will produce, plus a caption giving its source, its resolution (the loaded
 * image's natural size) and what Accept does with it, e.g. "Inside the file · 1000×1000 · kept" or
 * "In the album folder · 600×600 · kept · embedded will be cleared". `folderCover` is the URL of
 * the Folder cover in the album folder Accept will use, or null when it has none.
 */
export function useCoverPreview(
  track: PendingImport,
  candidateId: string | null,
  mode: CoverArtMode,
  folderCover: string | null,
) {
  const candidate = track.candidates.find((c) => c.id === candidateId)
  const outcome =
    chosenOutcome(track, folderCover, mode) ??
    (mode === 'file' ? fileOutcome(track, candidate, folderCover) : embeddedOutcome(track, candidate, folderCover))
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
