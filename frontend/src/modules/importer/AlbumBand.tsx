import type { ReactNode } from 'react'
import { CoverArt } from '../../shared/CoverArt'
import type { AlbumCandidate, IncomingAlbumDetail } from './api'
import { matchingText } from './albumPanel'
import { ArtistCredit } from './ArtistCredit'

type Props = {
  album: IncomingAlbumDetail
  chosen: AlbumCandidate | null
  /** The band's actions (Accept album, Reject album, Break up). */
  actions?: ReactNode
  /** Under them: what holds Accept album back, its progress or error, the library check. */
  notices?: ReactNode
}

/** The album panel's sticky band: the cover (the chosen Release's for now: album-review 06 adds
 * the Cover art mode and Change cover), the album name, its album artist, and where the files
 * came from. */
export function AlbumBand({ album, chosen, actions, notices }: Props) {
  const from = album.folder ? ` from ${album.folder}/` : ', grouped by hand'
  const matching = matchingText(album.matching, album.total)
  return (
    <header className="sticky top-0 z-10 flex flex-col gap-2 rounded-t border-b border-line bg-raised p-3">
      <div className="flex min-w-0 items-center gap-3">
        <CoverArt url={chosen?.cover_url} size="lg" />
        <div className="min-w-0">
          <h2 className="truncate font-semibold">{album.album ?? album.folder ?? 'Incoming album'}</h2>
          <p className="truncate text-sm">
            <ArtistCredit display={album.album_artist} separate={album.album_artists} />
          </p>
          <p className="truncate text-xs text-muted" data-album-files>
            {album.total} files{from}
          </p>
          {matching && (
            <p role="status" className="text-xs text-muted">
              {matching}
            </p>
          )}
        </div>
        {actions && <div className="ml-auto flex shrink-0 flex-wrap gap-2">{actions}</div>}
      </div>
      {notices}
    </header>
  )
}
