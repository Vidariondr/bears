import type { ReactNode } from 'react'
import { trackLength } from '../../shared/trackLength'
import type { AlbumMember, AlbumTrack, IncomingAlbumDetail } from './api'
import { trackLabel, withFileCount } from './albumPanel'
import { ArtistCredit } from './ArtistCredit'

type Props = {
  album: IncomingAlbumDetail
  /** Beside the heading: Edit tags (album-review 05). */
  headingActions?: ReactNode
  /** The file opened inline, and how to open (or, with null, close) one. */
  openMemberId?: string | null
  onOpen?: (memberId: string | null) => void
  /** The opened file's detail (its track picker and more), shown under its row. */
  detail?: (member: AlbumMember) => ReactNode
  /** A track as it will be written (Edit tags over the Release's); the Release's by default. */
  shown?: (track: AlbumTrack) => Pick<AlbumTrack, 'title' | 'artist' | 'artists'>
  /** While editing: a track's Edit tags inputs, in place of its title and credit. */
  editor?: (track: AlbumTrack) => ReactNode
  /** Above the tracks: Edit tags' album fields. */
  above?: ReactNode
  /** The album artist the credits are compared with (the edited one). */
  albumArtist?: string | null
}

/** The album panel's Tracks column: the chosen Release's tracks, each with its file under it
 * (Missing when none, both flagged when two), then the files on no track. A file opens inline. */
export function AlbumTracklist({
  album,
  headingActions,
  openMemberId = null,
  onOpen,
  detail,
  shown,
  editor,
  above,
  albumArtist = album.album_artist,
}: Props) {
  const members = new Map(album.members.map((m) => [m.id, m]))
  const tracks = album.tracks
  const file = (id: string, clash: boolean, indent: boolean) => {
    const member = members.get(id)
    if (!member) return null
    const open = openMemberId === id
    return (
      <div key={id}>
        <FileRow
          member={member}
          clash={clash}
          indent={indent}
          open={open}
          onClick={onOpen ? () => onOpen(open ? null : id) : undefined}
        />
        {open && detail?.(member)}
      </div>
    )
  }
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
      {tracks && above}
      {tracks && (
        <ol className="divide-y divide-line rounded border border-line">
          {tracks.map((track) => (
            <ReleaseTrackRow
              key={`${track.disc}-${track.position}`}
              number={trackLabel(track, tracks)}
              track={{ ...track, ...shown?.(track) }}
              albumArtist={albumArtist}
              editor={editor?.(track)}
            >
              {track.member_ids.length === 0 ? (
                <p className="pl-8 text-xs text-muted">Missing</p>
              ) : (
                track.member_ids.map((id) => file(id, track.member_ids.length > 1, true))
              )}
            </ReleaseTrackRow>
          ))}
        </ol>
      )}
      {tracks && album.not_on_release.length > 0 && (
        <div role="group" aria-label="Not on this Release" className="rounded border border-warning/60 p-2">
          <p className="text-xs font-semibold text-warning">Not on this Release</p>
          {album.not_on_release.map((id) => file(id, false, false))}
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
  /** Edit tags' inputs, in place of the title and credit. */
  editor?: ReactNode
  children?: ReactNode
}

/** One numbered Release track: number, title, its artist credit when it isn't the album
 * artist, length; then whatever goes under it (its files). Greyed when it has no file. */
export function ReleaseTrackRow({ number, track, albumArtist, editor, children }: TrackRowProps) {
  const missing = track.member_ids.length === 0
  return (
    <li data-release-track={number} data-missing={missing || undefined} className="px-2 py-1.5">
      <div className={`flex items-baseline gap-2 text-sm ${missing ? 'text-muted' : ''}`}>
        <span className="w-6 shrink-0 text-right text-xs tabular-nums text-muted">{number}</span>
        {editor ?? (
          <span className="min-w-0 flex-1">
            <span className="break-words">{track.title ?? '?'}</span>
            {track.artist && track.artist !== albumArtist && (
              <span className="text-xs text-muted">
                {' '}
                · <ArtistCredit display={track.artist} separate={track.artists} />
              </span>
            )}
          </span>
        )}
        <span className="shrink-0 text-xs tabular-nums text-muted">{trackLength(track.length)}</span>
      </div>
      {children}
    </li>
  )
}

type FileRowProps = {
  member: AlbumMember
  clash: boolean
  indent: boolean
  open: boolean
  onClick?: () => void
}

/** A file placed on a track ("↳ 01 - Debaser.flac"), or in the Not on this Release box; a
 * button that opens it inline. */
function FileRow({ member, clash, indent, open, onClick }: FileRowProps) {
  const tone = clash ? 'text-danger' : 'text-muted'
  return (
    <button
      type="button"
      data-album-file={member.file_name}
      aria-expanded={open}
      onClick={onClick}
      className={`flex w-full items-baseline gap-2 rounded text-left text-xs hover:bg-fg/5 ${indent ? 'pl-8' : ''} ${tone} ${
        open ? 'bg-fg/10' : ''
      }`}
    >
      <span className="min-w-0 flex-1 break-words">
        {indent && '↳ '}
        {member.file_name}
        {clash && ' · same track'}
      </span>
      <span className="shrink-0 tabular-nums">{trackLength(member.length)}</span>
    </button>
  )
}
