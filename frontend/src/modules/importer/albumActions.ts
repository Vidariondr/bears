import type { AlbumAccept, AlbumTrack, HandledAlbum } from './api'
import { trackLabel } from './albumPanel'

/** A choice in a file's track picker: a track by its placement key ("<disc>-<position>"), or
 * null for Not on this Release. */
export type TrackOption = { key: string | null; label: string }

export function trackKey(track: Pick<AlbumTrack, 'disc' | 'position'>): string {
  return `${track.disc}-${track.position}`
}

/** The track picker's choices: Not on this Release, then every track ("5. Debaser"). */
export function trackOptions(tracks: AlbumTrack[]): TrackOption[] {
  return [
    { key: null, label: 'Not on this Release' },
    ...tracks.map((t) => ({ key: trackKey(t), label: `${trackLabel(t, tracks)}. ${t.title ?? '?'}` })),
  ]
}

/** The track a file is on, by its placement key; null when on none. */
export function placementOf(memberId: string, tracks: AlbumTrack[]): string | null {
  const track = tracks.find((t) => t.member_ids.includes(memberId))
  return track ? trackKey(track) : null
}

/** The band's Accept album button: what pressing it does now. */
export function acceptButtonText(accept: AlbumAccept | null, replaces: boolean): string {
  if (accept?.status === 'running') return `Adding ${Math.min(accept.done + 1, accept.total)} of ${accept.total}…`
  if (accept?.status === 'failed') return 'Try again'
  return replaces ? 'Replace anyway' : 'Accept album'
}

/** Recently handled's entry: "Accepted Doolittle, 8 of 14 tracks". */
export function handledAlbumText(entry: HandledAlbum): string {
  const verb = entry.action === 'accepted' ? 'Accepted' : 'Rejected'
  const count = entry.tracks === entry.total ? String(entry.tracks) : `${entry.tracks} of ${entry.total}`
  return `${verb} ${entry.album ?? 'Incoming album'}, ${count} ${entry.total === 1 ? 'track' : 'tracks'}`
}
