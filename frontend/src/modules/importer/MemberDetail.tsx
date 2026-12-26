import { AudioPlayer } from '../../shared/AudioPlayer'
import { isPreviewable } from '../../shared/formats'
import { trackLength } from '../../shared/trackLength'
import { pendingAudioUrl, type AlbumMember, type AlbumTrack, type ShownTags } from './api'
import { placementOf, trackOptions } from './albumActions'
import { BUTTON_SECONDARY, INPUT } from './tagFields'

type Props = {
  member: AlbumMember
  /** The chosen Release's tracks for the track picker; null in Tag by hand (no picker). */
  tracks: AlbumTrack[] | null
  busy: boolean
  onPlace: (track: string | null) => void
  onTakeOut: () => void
  onReject: () => void
  /** Match it again (its matching hit an error). */
  onRetry: () => void
  onClose: () => void
}

const FIELDS: { label: string; key: keyof ShownTags }[] = [
  { label: 'Title', key: 'title' },
  { label: 'Artist', key: 'artist' },
  { label: 'Album', key: 'album' },
  { label: 'Track', key: 'track' },
]

function shown(value: string | number | null | undefined): string {
  return value === null || value === undefined || value === '' ? '—' : String(value)
}

/** A file of an Incoming album, opened inline under its track: its track picker, where it is,
 * a player, what's in the file next to what Accept album writes, Take out of album and Reject.
 * The panel's only player: one file is open at a time. */
export function MemberDetail({ member, tracks, busy, onPlace, onTakeOut, onReject, onRetry, onClose }: Props) {
  const placement = tracks ? placementOf(member.id, tracks) : null
  return (
    <div data-member-detail={member.id} className="mt-1 space-y-2 rounded border border-line bg-raised p-2 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        {tracks ? (
        <label className="flex min-w-0 flex-1 items-center gap-2">
          <span className="text-muted">Track</span>
          <select
            value={placement ?? ''}
            disabled={busy}
            onChange={(e) => onPlace(e.target.value === '' ? null : e.target.value)}
            className={`${INPUT} min-w-0 flex-1`}
          >
            {trackOptions(tracks).map((option) => (
              <option key={option.key ?? ''} value={option.key ?? ''}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
        ) : (
          <span className="flex-1" />
        )}
        <button type="button" onClick={onClose} className={BUTTON_SECONDARY}>
          Close
        </button>
      </div>
      <p className="break-all text-muted" title="In the import folder">
        {member.path}
      </p>
      <p className="text-muted">
        {member.format} · {trackLength(member.length)}
      </p>
      {member.error && (
        <div className="flex flex-wrap items-center gap-2">
          <p className="min-w-0 flex-1 text-danger">{member.error}</p>
          {member.status === 'error' && (
            <button type="button" disabled={busy} onClick={onRetry} className={BUTTON_SECONDARY}>
              Retry
            </button>
          )}
        </div>
      )}
      <AudioPlayer key={member.id} src={pendingAudioUrl(member.id)} previewable={isPreviewable(member.path)} />
      <table aria-label="In the file and what it will be" className="w-full table-fixed">
        <thead>
          <tr className="text-left text-muted">
            <th scope="col" className="w-16 font-normal" />
            <th scope="col" className="font-normal">In the file</th>
            <th scope="col" className="font-normal">Will be</th>
          </tr>
        </thead>
        <tbody>
          {FIELDS.map(({ label, key }) => {
            const now = member.file_tags[key]
            const then = member.will_be?.[key]
            const changed = member.will_be !== null && String(now ?? '') !== String(then ?? '')
            return (
              <tr key={key}>
                <th scope="row" className="text-left font-normal text-muted">
                  {label}
                </th>
                <td className="break-words">{shown(now)}</td>
                <td className={`break-words ${changed ? 'font-semibold' : ''}`}>
                  {member.will_be ? shown(then) : '—'}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={busy} onClick={onTakeOut} className={BUTTON_SECONDARY}>
          Take out of album
        </button>
        <button type="button" disabled={busy} onClick={onReject} className={BUTTON_SECONDARY}>
          Reject
        </button>
      </div>
    </div>
  )
}
