import type { AlbumFields, AlbumTag, AlbumTagChanges } from './api'
import { NAME_SEPARATOR, parseTag } from './trackForm'

/** Edit album's inputs, one per album-level field, as typed text. */
export type AlbumForm = Record<AlbumTag, string>

export const ALBUM_FIELDS: { key: AlbumTag; label: string; wide?: boolean }[] = [
  { key: 'album', label: 'Album', wide: true },
  { key: 'album_artist', label: 'Album artist' },
  { key: 'album_artists', label: 'Separate album artists' },
  { key: 'year', label: 'Year' },
]

/** Shown in a field whose tracks differ; it stays empty, so the tracks keep their own values. */
export const MIXED = '(mixed)'

export function albumFormFromFields(fields: AlbumFields): AlbumForm {
  const form = {} as AlbumForm
  for (const { key } of ALBUM_FIELDS) {
    const { value } = fields[key]
    form[key] = Array.isArray(value) ? value.join(NAME_SEPARATOR) : value == null ? '' : String(value)
  }
  return form
}

/** The fields Save sends to every track (null clears). A mixed field changes only once
 * something is typed into it. */
export function albumFormChanges(fields: AlbumFields, form: AlbumForm): AlbumTagChanges {
  const changes: Record<string, unknown> = {}
  for (const { key } of ALBUM_FIELDS) {
    const value = parseTag(key, form[key])
    const { value: before, mixed } = fields[key]
    if (mixed) {
      if (value !== null) changes[key] = value
    } else if (JSON.stringify(value) !== JSON.stringify(Array.isArray(before) && !before.length ? null : before)) {
      changes[key] = value
    }
  }
  return changes as AlbumTagChanges
}

export function invalidAlbumFields(form: AlbumForm): AlbumTag[] {
  return form.year.trim() !== '' && !/^\d+$/.test(form.year.trim()) ? ['year'] : []
}
