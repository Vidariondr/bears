import type { LibraryFit } from './api'

/** "Fills track 1 of Discovery" ("… (requested)" when downloaded for it) / "Already in your
 * Library as Discovery track 1", weaker ("Probably …") when only the title and length matched. */
export function libraryFitText(fit: LibraryFit): string {
  const album = fit.album ?? 'the album'
  const position = fit.discs > 1 ? `disc ${fit.disc} track ${fit.track}` : `track ${fit.track}`
  const text =
    fit.kind === 'fills'
      ? `fills ${position} of ${album}${fit.requested ? ' (requested)' : ''}`
      : `already in your Library as ${album} ${position}`
  return fit.probable ? `Probably ${text}` : text[0].toUpperCase() + text.slice(1)
}
