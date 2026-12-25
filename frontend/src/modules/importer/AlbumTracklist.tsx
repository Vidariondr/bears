import type { ReactNode } from 'react'
import { trackLength } from '../../shared/trackLength'
import type { AlbumMember, AlbumTrack, IncomingAlbumDetail } from './api'
import { trackLabel, withFileCount } from './albumPanel'
import { ArtistCredit } from './ArtistCredit'

type Props = {
  album: IncomingAlbumDetail
  /** Beside the heading: Edit tags (album-review 05). */
  headingActions?: ReactNode
}

/** The album panel's Tracks column: the chosen Release's tracks, each with its file under it
 * (Missing when none, both flagged when two), then the files on no track. */
export function AlbumTracklist({ album, headingActions }: Props) {
  const members = new Map(album.members.map((m) => [m.id, m]))
  const tracks = album.tracks
  return (
    <section aria-label="Tracks" className="min-w-0 space-y-2">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">Tracks{tracks ? ` · ${withFileCount(tracks)}` : ''}</h3>
        {headingActions}
      </div>
      {album.tracklist_error && <p className="text-sm text-warning">{album.tracklist_error}</p>}
      {tracks === null && !album.tracklist_error && (
        <p className="text-sm text-muted">Choose a Release to see its tracks.</p>
      )}
      {tracks && (
        <ol className="divide-y divide-line rounded border border-line">
          {tracks.map((track) => (
            <ReleaseTrackRow
              key={`${track.disc}-${track.position}`}
              number={trackLabel(track, tracks)}
              track={track}
              albumArtist={album.album_artist}
            >
              {track.member_ids.length === 0 ? (
                <p className="pl-8 text-xs text-muted">Missing</p>
              ) : (
                track.member_ids.map((id) => (
                  <FileRow key={id} member={members.get(id)} clash={track.member_ids.length > 1} />
                ))
              )}
            </ReleaseTrackRow>
          ))}
        </ol>
      )}
      {tracks && album.not_on_release.length > 0 && (
        <div role="group" aria-label="Not on this Release" className="rounded border border-warning/60 p-2">
          <p className="text-xs font-semibold text-warning">Not on this Release</p>
          {album.not_on_release.map((id) => (
            <FileRow key={id} member={members.get(id)} indent={false} />
          ))}
        </div>
      )}
    </section>
  )
}

type TrackRowProps = {
  number: string
  track: Pick<AlbumTrack, 'title' | 'artist' | 'artists' | 'length' | 'member_ids'>
  /** The credit is shown only when it isn't this. */
  albumArtist: string | null
  children?: ReactNode
}

/** One numbered Release track: number, title, its artist credit when it isn't the album
 * artist, length; then whatever goes under it (its files). Greyed when it has no file. */
export function ReleaseTrackRow({ number, track, albumArtist, children }: TrackRowProps) {
  const missing = track.member_ids.length === 0
  return (
    <li data-release-track={number} data-missing={missing || undefined} className="px-2 py-1.5">
      <div className={`flex items-baseline gap-2 text-sm ${missing ? 'text-muted' : ''}`}>
        <span className="w-6 shrink-0 text-right text-xs tabular-nums text-muted">{number}</span>
        <span className="min-w-0 flex-1">
          <span className="break-words">{track.title ?? '?'}</span>
          {track.artist && track.artist !== albumArtist && (
            <span className="text-xs text-muted">
              {' '}
              · <ArtistCredit display={track.artist} separate={track.artists} />
            </span>
          )}
        </span>
        <span className="shrink-0 text-xs tabular-nums text-muted">{trackLength(track.length)}</span>
      </div>
      {children}
    </li>
  )
}

/** A file placed on a track ("↳ 01 - Debaser.flac"), or in the Not on this Release box. */
function FileRow({ member, clash = false, indent = true }: { member?: AlbumMember; clash?: boolean; indent?: boolean }) {
  if (!member) return null
  return (
    <p
      data-album-file={member.file_name}
      className={`flex items-baseline gap-2 text-xs ${indent ? 'pl-8' : ''} ${clash ? 'text-danger' : 'text-muted'}`}
    >
      <span className="min-w-0 flex-1 break-words">
        {indent && '↳ '}
        {member.file_name}
        {clash && ' · same track'}
      </span>
      <span className="shrink-0 tabular-nums">{trackLength(member.length)}</span>
    </p>
  )
}
