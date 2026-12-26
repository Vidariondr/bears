import { useId } from 'react'
import type { AlbumTrack } from './api'
import {
  shownAlbum,
  shownTrack,
  type AlbumField,
  type EditsDraft,
  type ReleaseAlbum,
  type TrackField,
} from './albumTagEdits'
import { trackKey } from './albumActions'
import { ArtistCredit } from './ArtistCredit'
import { INPUT } from './tagFields'

export const SEPARATE_PLACEHOLDER = 'Name; Name (empty: Navidrome splits it)'

type FieldProps = {
  label: string
  value: string
  onChange: (value: string) => void
  /** Outlined: the user changed it. */
  edited?: boolean
  placeholder?: string
  inputMode?: 'numeric'
  className?: string
}

/** One labelled input of the album panel's tag forms; the labels line up (`w-24`). */
export function TagInput({ label, value, onChange, edited = false, placeholder, inputMode, className = '' }: FieldProps) {
  const id = useId()
  return (
    <div className={`flex min-w-0 items-center gap-2 ${className}`}>
      <label htmlFor={id} className="w-24 shrink-0 text-xs text-muted">
        {label}
      </label>
      <input
        id={id}
        type="text"
        value={value}
        inputMode={inputMode}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        data-edited={edited || undefined}
        className={`${INPUT} min-w-0 flex-1 ${edited ? 'outline outline-2 outline-accent' : ''}`}
      />
    </div>
  )
}

const ALBUM_FIELDS: { field: AlbumField; label: string }[] = [
  { field: 'album', label: 'Album' },
  { field: 'album_artist', label: 'Album artist' },
  { field: 'year', label: 'Year' },
  { field: 'genre', label: 'Genre' },
  { field: 'album_artists', label: 'Separate album artists' },
]

type AlbumProps = {
  release: ReleaseAlbum
  draft: EditsDraft
  onChange: (field: AlbumField, value: string) => void
}

/** Edit tags' album-wide fields over the chosen Release's. */
export function AlbumFieldsForm({ release, draft, onChange }: AlbumProps) {
  const shown = shownAlbum(release, draft)
  const value = (field: AlbumField) => (field === 'album_artists' ? shown.album_artistsText : shown[field])
  return (
    <div data-album-fields="" className="space-y-1 rounded border border-line p-2">
      {ALBUM_FIELDS.map(({ field, label }) => (
        <TagInput
          key={field}
          label={label}
          value={value(field)}
          edited={draft.album[field] !== undefined}
          inputMode={field === 'year' ? 'numeric' : undefined}
          placeholder={field === 'album_artists' ? SEPARATE_PLACEHOLDER : undefined}
          onChange={(v) => onChange(field, v)}
        />
      ))}
      <p className="pl-26 text-xs text-muted">
        <ArtistCredit display={shown.album_artist} separate={shown.album_artists} />
      </p>
    </div>
  )
}

type TrackProps = {
  track: AlbumTrack
  draft: EditsDraft
  onChange: (field: TrackField, value: string) => void
}

/** Edit tags' Title, Artist and Separate artists of one Release track, with its credit under
 * them as Navidrome will read it. */
export function TrackFieldsForm({ track, draft, onChange }: TrackProps) {
  const shown = shownTrack(track, draft)
  const edit = draft.tracks[trackKey(track)] ?? {}
  return (
    <div className="min-w-0 flex-1 space-y-1">
      <TagInput label="Title" value={shown.title} edited={edit.title !== undefined} onChange={(v) => onChange('title', v)} />
      <TagInput label="Artist" value={shown.artist} edited={edit.artist !== undefined} onChange={(v) => onChange('artist', v)} />
      <TagInput
        label="Separate artists"
        value={shown.artistsText}
        edited={edit.artists !== undefined}
        placeholder={SEPARATE_PLACEHOLDER}
        onChange={(v) => onChange('artists', v)}
      />
      <p className="pl-26 text-xs text-muted" data-edited-credit="">
        <ArtistCredit display={shown.artist} separate={shown.artists} />
      </p>
    </div>
  )
}
