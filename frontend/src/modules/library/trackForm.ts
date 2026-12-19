import type { EditableTag, TagChanges, TrackTags } from './api'

/** The track modal's inputs, one per tag, all as typed text. */
export type TrackForm = Record<EditableTag, string>

export const TRACK_FIELDS: { key: EditableTag; label: string; wide?: boolean }[] = [
  { key: 'title', label: 'Title', wide: true },
  { key: 'artist', label: 'Artist' },
  { key: 'artists', label: 'Separate artists' },
  { key: 'album', label: 'Album' },
  { key: 'album_artist', label: 'Album artist' },
  { key: 'album_artists', label: 'Separate album artists' },
  { key: 'track', label: 'Track' },
  { key: 'disc', label: 'Disc' },
  { key: 'year', label: 'Year' },
  { key: 'genre', label: 'Genre' },
  { key: 'musicbrainz_trackid', label: 'MusicBrainz Recording Id' },
  { key: 'musicbrainz_releasetrackid', label: 'MusicBrainz Release Track Id' },
  { key: 'musicbrainz_albumid', label: 'MusicBrainz Album Id' },
]

const NUMBER_FIELDS: EditableTag[] = ['track', 'disc', 'year']
const LIST_FIELDS: EditableTag[] = ['artists', 'album_artists', 'genre']

/** How Separate artists (and genres) are typed in one input. */
export const NAME_SEPARATOR = '; '

export function formFromTags(tags: TrackTags): TrackForm {
  const form = {} as TrackForm
  for (const { key } of TRACK_FIELDS) {
    const value = tags[key]
    form[key] = Array.isArray(value) ? value.join(NAME_SEPARATOR) : value == null ? '' : String(value)
  }
  return form
}

function names(text: string): string[] {
  return text
    .split(';')
    .map((name) => name.trim())
    .filter((name) => name !== '')
}

/** The input's value as the tag it writes; null when blank. */
export function parseTag(key: EditableTag, text: string): string | number | string[] | null {
  if (LIST_FIELDS.includes(key)) {
    const list = names(text)
    return list.length ? list : null
  }
  const trimmed = text.trim()
  if (trimmed === '') return null
  return NUMBER_FIELDS.includes(key) ? Number(trimmed) : trimmed
}

function same(a: unknown, b: unknown): boolean {
  return JSON.stringify(a ?? null) === JSON.stringify(b ?? null)
}

/** The fields whose input differs from the track's tags, as Save sends them (null clears). */
export function formChanges(tags: TrackTags, form: TrackForm): TagChanges {
  const changes: Record<string, unknown> = {}
  for (const { key } of TRACK_FIELDS) {
    const value = parseTag(key, form[key])
    const before = LIST_FIELDS.includes(key) && Array.isArray(tags[key]) && !(tags[key] as string[]).length ? null : tags[key]
    if (!same(value, before)) changes[key] = value
  }
  return changes as TagChanges
}

/** Number inputs that don't hold a whole number. */
export function invalidFields(form: TrackForm): EditableTag[] {
  return NUMBER_FIELDS.filter((key) => form[key].trim() !== '' && !/^\d+$/.test(form[key].trim()))
}
