import type { TagsOverride, TrackCandidate } from './api'

export type ManualFormState = {
  title: string
  artist: string
  album: string
  album_artist: string
  track: string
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
  ['year', 'Year'],
  ['artists', 'Separate artists'],
  ['album_artists', 'Separate album artists'],
] as const

/** How the form writes Separate artists in one field. */
export const NAME_SEPARATOR = '; '

// `existing_tags` uses the Candidate field names (core.tags vocabulary), so the tag
// comparison can show "what's in the file now" next to "what accepting will write".
// Only scalar tag fields: a Candidate's other keys (e.g. existing_album_tracks) aren't tags.
type TagKey = 'title' | 'artist' | 'album' | 'album_artist' | 'track' | 'year'

export const FIELD_MAP: { label: string; candidateKey: TagKey & keyof TrackCandidate }[] = [
  { label: 'Title', candidateKey: 'title' },
  { label: 'Artist', candidateKey: 'artist' },
  { label: 'Album', candidateKey: 'album' },
  { label: 'Album artist', candidateKey: 'album_artist' },
  { label: 'Track', candidateKey: 'track' },
  { label: 'Year', candidateKey: 'year' },
]

export function formFromCandidate(candidate: TrackCandidate | undefined): ManualFormState {
  if (!candidate) return EMPTY_FORM
  return {
    title: candidate.title ?? '',
    artist: candidate.artist ?? '',
    album: candidate.album ?? '',
    album_artist: candidate.album_artist ?? '',
    track: candidate.track != null ? String(candidate.track) : '',
    year: candidate.year != null ? String(candidate.year) : '',
    artists: (candidate.artists ?? []).join(NAME_SEPARATOR),
    album_artists: (candidate.album_artists ?? []).join(NAME_SEPARATOR),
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
    year: form.year.trim() && !Number.isNaN(Number(form.year)) ? Number(form.year) : null,
    artists: names(form.artists),
    album_artists: names(form.album_artists),
  }
}

/** A Separate artists field's names; blank entries dropped, so a cleared field sends no list. */
function names(field: string): string[] {
  return field
    .split(NAME_SEPARATOR.trim())
    .map((name) => name.trim())
    .filter((name) => name !== '')
}

export const BUTTON_PRIMARY =
  'rounded bg-accent px-2 py-1 text-xs font-semibold text-accent-fg hover:brightness-110 disabled:bg-line disabled:text-muted'
export const BUTTON_SECONDARY =
  'rounded border border-line bg-raised px-2 py-1 text-xs hover:bg-fg/5 disabled:opacity-50'
export const INPUT =
  'rounded border border-line bg-raised px-1 py-0.5 text-sm text-fg'
