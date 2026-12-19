import type { CoverArtMode } from '../../shared/covers'

/** What Change cover does to the album's files under the Cover art mode, for the modal's note.
 * Navidrome shows a Folder cover before any Embedded cover, so embedded mode says so when the
 * album folder has one. */
export function coverChangeNote(mode: CoverArtMode, hasFolderCover: boolean, scattered: boolean): string {
  if (mode === 'file') {
    const where = scattered
      ? 'becomes the cover file in each of the album’s folders'
      : hasFolderCover
        ? 'replaces the cover file in the album folder'
        : 'becomes the cover file in the album folder'
    return `The cover you pick ${where}; covers embedded in the tracks are removed.`
  }
  const embedded = 'The cover you pick is embedded in every track of this album.'
  return hasFolderCover ? `${embedded} Navidrome will still show the cover file in the album folder.` : embedded
}
