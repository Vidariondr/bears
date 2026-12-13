import type { TagsOverride, TrackCandidate } from './api'

export type ManualFormState = {
  title: string
  artist: string
  album: string
  album_artist: string
  track: string
  year: string
}

export const EMPTY_FORM: ManualFormState = {
  title: '',
  artist: '',
  album: '',
  album_artist: '',
  track: '',
  year: '',
}

export const FORM_FIELDS = [
  ['title', 'Title'],
  ['artist', 'Artist'],
  ['album', 'Album'],
  ['album_artist', 'Album artist'],
  ['track', 'Track'],
  ['year', 'Year'],
] as const

// Maps a Candidate's field to the raw mutagen-style key `existing_tags` uses, so the tag
// comparison can show "what's in the file now" next to "what accepting will write".
export const FIELD_MAP: { label: string; candidateKey: keyof TrackCandidate; tagKey: string }[] = [
  { label: 'Title', candidateKey: 'title', tagKey: 'title' },
  { label: 'Artist', candidateKey: 'artist', tagKey: 'artist' },
  { label: 'Album', candidateKey: 'album', tagKey: 'album' },
  { label: 'Album artist', candidateKey: 'album_artist', tagKey: 'albumartist' },
  { label: 'Track', candidateKey: 'track', tagKey: 'tracknumber' },
  { label: 'Year', candidateKey: 'year', tagKey: 'date' },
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
  }
}

export const BUTTON_PRIMARY =
  'rounded bg-bear-yellow-500 px-2 py-1 text-xs font-semibold text-bear-brown-900 hover:bg-bear-yellow-300 disabled:opacity-50'
export const BUTTON_SECONDARY =
  'rounded border border-bear-brown-300 px-2 py-1 text-xs hover:bg-bear-brown-100 disabled:opacity-50 dark:hover:bg-bear-brown-700'
export const INPUT =
  'rounded border border-bear-brown-300 bg-transparent px-1 py-0.5 text-sm text-bear-brown-900 dark:text-bear-yellow-100'
