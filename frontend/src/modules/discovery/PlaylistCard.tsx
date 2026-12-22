import type { ReactNode } from 'react'
import { Link } from 'react-router'
import type { PlaylistCard as Card, SeriesInfo } from './api'
import { cardDate, playlistTitle, trackCounts } from './labels'
import { Mosaic, NewMark } from './Mosaic'

/** Where a Playlist's own page lives. */
export function playlistPath(id: number): string {
  return `/discovery/playlists/${id}`
}

/**
 * One Playlist in its series' row: the cover mosaic, its date with "New" until opened, and its
 * track counts. `children` sit on top of the card (e.g. its delete button), shown on hover.
 */
export function PlaylistCard({ playlist, series, children }: { playlist: Card; series: SeriesInfo; children?: ReactNode }) {
  return (
    <li className="group relative w-40 shrink-0">
      <Link
        to={playlistPath(playlist.id)}
        title={playlistTitle(series, playlist.date)}
        className="flex w-full flex-col gap-1.5 rounded p-1 text-left hover:bg-fg/5"
      >
        <Mosaic covers={playlist.covers} className="size-38" />
        <span className="flex items-center gap-1.5 text-sm font-semibold">
          {cardDate(playlist.date)} {playlist.new && <NewMark />}
        </span>
        <span className="text-xs text-muted">{trackCounts(playlist.track_count, playlist.in_library)}</span>
      </Link>
      {children}
    </li>
  )
}
