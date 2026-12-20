import type { LibraryFit } from './api'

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
