import type { ReactNode } from 'react'
import type { IncomingAlbumDetail } from './api'
import { matchingText } from './albumPanel'
import { AlbumChangeCover } from './AlbumChangeCover'
import { ArtistCredit } from './ArtistCredit'
import { useAlbumCover } from './CoverPreview'

type Props = {
  album: IncomingAlbumDetail
  /** The band's actions (Accept album, Reject album, Break up). */
  actions?: ReactNode
  /** Under them: what holds Accept album back, its progress or error, the library check. */
  notices?: ReactNode
  /** Change cover changed the album's Chosen cover; the panel swaps in the answer. */
  onAlbumUpdated: (album: IncomingAlbumDetail) => void
}

/** The album panel's sticky band: the one cover Accept album gives every file, captioned with
 * its resolution and what Accept album does with it, and Change cover; the album name, its
 * album artist, and where the files came from. */
export function AlbumBand({ album, actions, notices, onAlbumUpdated }: Props) {
  const from = album.folder ? ` from ${album.folder}/` : ', grouped by hand'
  const matching = matchingText(album.matching, album.total)
  const cover = useAlbumCover(album.cover)
  return (
    <header className="sticky top-0 z-10 flex flex-col gap-2 rounded-t border-b border-line bg-raised p-3">
      <div className="flex min-w-0 items-start gap-3">
        <div className="flex w-28 shrink-0 flex-col items-start gap-1">
          {cover.image}
          <p className="text-xs text-muted" title={cover.source} data-cover-caption>
            {cover.caption}
          </p>
          <AlbumChangeCover album={album} onAlbumUpdated={onAlbumUpdated} />
        </div>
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
