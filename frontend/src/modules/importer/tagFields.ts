import { namesOf, namesText } from './albumTagEdits'
import type { TagsOverride, TrackCandidate } from './api'

export type ManualFormState = {
  title: string
  artist: string
  album: string
  album_artist: string
  track: string
  disc: string
  year: string
  /** Separate artists, names separated by "; ". */
  artists: string
  album_artists: string
}

export const EMPTY_FORM: ManualFormState = {
  title: '',
  artist: '',
  album: '',
  album_artist: '',
  track: '',
  disc: '',
  year: '',
  artists: '',
  album_artists: '',
}

export const FORM_FIELDS = [
  ['title', 'Title'],
  ['artist', 'Artist'],
  ['album', 'Album'],
  ['album_artist', 'Album artist'],
  ['track', 'Track'],
  ['disc', 'Disc'],
  ['year', 'Year'],
  ['artists', 'Separate artists'],
  ['album_artists', 'Separate album artists'],
] as const

// How the form writes Separate artists in one field.
export { NAME_SEPARATOR } from './albumTagEdits'

// `existing_tags` uses the Candidate field names (core.tags vocabulary), so the tag
// comparison can show "what's in the file now" next to "what accepting will write".
// Only scalar tag fields: a Candidate's other keys (e.g. existing_album_tracks) aren't tags.
type TagKey = 'title' | 'artist' | 'album' | 'album_artist' | 'track' | 'disc' | 'year'

export const FIELD_MAP: { label: string; candidateKey: TagKey & keyof TrackCandidate }[] = [
  { label: 'Title', candidateKey: 'title' },
  { label: 'Artist', candidateKey: 'artist' },
  { label: 'Album', candidateKey: 'album' },
  { label: 'Album artist', candidateKey: 'album_artist' },
  { label: 'Track', candidateKey: 'track' },
  { label: 'Disc', candidateKey: 'disc' },
  { label: 'Year', candidateKey: 'year' },
]

/** What the tag comparison's Proposed cell says for one field: what Accept will leave in the
 * file. A field `proposed` leaves blank keeps the file's value (Accept only writes the fields it
 * is given), so it shows that value marked "kept"; only a field neither side has is "—". Except a
 * disc the Library album being joined has none of (`disc_cleared`): Accept removes the file's. */
export function proposedCell(
  existingTags: Record<string, string | number | string[]>,
  proposed:
    | (Partial<Record<TagKey, string | number | null | undefined>> & { disc_cleared?: boolean })
    | undefined,
  key: TagKey,
): { text: string; style: 'changed' | 'unchanged' } {
  const current = present(existingTags[key])
  const value = present(proposed?.[key])
  if (value === null && key === 'disc' && proposed?.disc_cleared) {
    return { text: '—', style: current === null ? 'unchanged' : 'changed' }
  }
  if (value === null) {
    return { text: current === null ? '—' : `${current} · kept`, style: 'unchanged' }
  }
  return { text: value, style: value === current ? 'unchanged' : 'changed' }
}

function present(value: string | number | string[] | null | undefined): string | null {
  return value == null || value === '' ? null : String(value)
}

export function formFromCandidate(candidate: TrackCandidate | undefined): ManualFormState {
  if (!candidate) return EMPTY_FORM
  return {
    title: candidate.title ?? '',
    artist: candidate.artist ?? '',
    album: candidate.album ?? '',
    album_artist: candidate.album_artist ?? '',
    track: candidate.track != null ? String(candidate.track) : '',
    disc: candidate.disc != null ? String(candidate.disc) : '',
    year: candidate.year != null ? String(candidate.year) : '',
    artists: namesText(candidate.artists ?? []),
    album_artists: namesText(candidate.album_artists ?? []),
  }
}

// The manual-edit form is a full snapshot of the Candidate, so every field is sent explicitly
// (null when blank) rather than only the non-empty ones — otherwise a field the user clears to
// remove it would be silently omitted and the Candidate's original value would survive the merge.
export function buildOverride(form: ManualFormState): TagsOverride {
  return {
    title: form.title.trim() || null,
    artist: form.artist.trim() || null,
    album: form.album.trim() || null,
    album_artist: form.album_artist.trim() || null,
    track: form.track.trim() && !Number.isNaN(Number(form.track)) ? Number(form.track) : null,
    disc: form.disc.trim() && !Number.isNaN(Number(form.disc)) ? Number(form.disc) : null,
    year: form.year.trim() && !Number.isNaN(Number(form.year)) ? Number(form.year) : null,
    artists: namesOf(form.artists),
    album_artists: namesOf(form.album_artists),
  }
}

export { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from '../../shared/controls'
