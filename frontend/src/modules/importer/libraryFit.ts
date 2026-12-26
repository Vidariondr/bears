import type { LibraryFit, TrackCandidate } from './api'

/** "Fills track 1 of Discovery" ("… (requested)" when downloaded for it) / "Already in your
 * Library as Discovery track 1", weaker ("Probably …") when only the title and length matched.
 * One joining an album by its name says how the track's own album differs from it. */
export function libraryFitText(fit: LibraryFit): string {
  const album = fit.album ?? 'the album'
  if (fit.kind === 'joins') {
    return fit.track_album === fit.album
      ? `This track is from another release of “${album}”; Accept files it under yours.`
      : `This track says “${fit.track_album ?? ''}”; Accept files it under your “${album}”.`
  }
  const position = (fit.discs ?? 1) > 1 ? `disc ${fit.disc} track ${fit.track}` : `track ${fit.track}`
  const text =
    fit.kind === 'fills'
      ? `fills ${position} of ${album}${fit.requested ? ' (requested)' : ''}`
      : `already in your Library as ${album} ${position}`
  return fit.probable ? `Probably ${text}` : text[0].toUpperCase() + text.slice(1)
}

/** The "Adds to <album> in your Library" badge: the Library album a Candidate joins, one detail
 * (the Missing track it fills, the name the track came with, or the album's track count) and
 * what Accept will do. Null for one that joins nothing, a duplicate or a Replacement. */
export type JoiningBadge = { album: string; detail: string | null; tooltip: string }

export function joiningBadge(candidate: TrackCandidate): JoiningBadge | null {
  if (candidate.replacement) return null
  const fit = candidate.library_fit
  if (fit) {
    const album = fit.album ?? candidate.album ?? 'the album'
    if (fit.kind === 'joins') {
      const detail =
        fit.track_album === fit.album ? 'from another release' : `the track says “${fit.track_album ?? ''}”`
      return { album, detail, tooltip: libraryFitText(fit) }
    }
    if (fit.kind !== 'fills') return null
    const position = (fit.discs ?? 1) > 1 ? `disc ${fit.disc} track ${fit.track}` : `track ${fit.track}`
    const detail = `${fit.probable ? 'probably ' : ''}fills ${position}${fit.requested ? ' (requested)' : ''}`
    return { album, detail, tooltip: 'Accepting it adds the missing track to this album in your Library' }
  }
  if (!candidate.fits_existing_album) return null
  const count = candidate.existing_album_track_count
  return {
    album: candidate.album ?? 'the album',
    detail: count != null ? `${count} ${count === 1 ? 'track' : 'tracks'} already` : null,
    tooltip: "Accepting it adds the track to this album's folder in your Library",
  }
}
