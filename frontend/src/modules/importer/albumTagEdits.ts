import type { AlbumTagEdits, AlbumTrack, HandRow, HandTags } from './api'
import { trackKey } from './albumActions'

/** How a form writes Separate artists in one field. */
export const NAME_SEPARATOR = '; '

/** A Separate artists field's names, blank ones dropped: empty means Navidrome splits it. */
export function namesOf(text: string): string[] {
  return text
    .split(NAME_SEPARATOR.trim())
    .map((name) => name.trim())
    .filter((name) => name !== '')
}

/** A Separate artists list as the field shows it. */
export function namesText(names: readonly string[]): string {
  return names.join(NAME_SEPARATOR)
}

export type AlbumField = 'album' | 'album_artist' | 'year' | 'genre' | 'album_artists'
export type TrackField = 'title' | 'artist' | 'artists'

/** Edit tags as typed: only the edited fields, as the inputs hold them. Tracks are keyed by
 * "<disc>-<position>". */
export type EditsDraft = {
  album: Partial<Record<AlbumField, string>>
  tracks: Record<string, Partial<Record<TrackField, string>>>
}

export const EMPTY_DRAFT: EditsDraft = { album: {}, tracks: {} }

/** The Release's album-wide tags as the form starts from them. */
export type ReleaseAlbum = {
  album: string | null
  album_artist: string | null
  album_artists: string[]
  year?: number | null
  genre?: string[]
}

type ReleaseTrack = Pick<AlbumTrack, 'disc' | 'position' | 'title' | 'artist' | 'artists'>

/** A track as Accept album will write it: the Release's, the user's edits over them. An edited
 * Artist without typed Separate artists has none (Navidrome splits it). */
export function shownTrack(track: ReleaseTrack, draft: EditsDraft) {
  const edit = draft.tracks[trackKey(track)] ?? {}
  const artistsText = edit.artists ?? (edit.artist !== undefined ? '' : namesText(track.artists))
  return {
    title: edit.title ?? track.title ?? '',
    artist: edit.artist ?? track.artist ?? '',
    artistsText,
    artists: namesOf(artistsText),
  }
}

/** The album-wide tags as Accept album will write them; like `shownTrack`. */
export function shownAlbum(album: ReleaseAlbum, draft: EditsDraft) {
  const edit = draft.album
  const albumArtistsText =
    edit.album_artists ?? (edit.album_artist !== undefined ? '' : namesText(album.album_artists))
  return {
    album: edit.album ?? album.album ?? '',
    album_artist: edit.album_artist ?? album.album_artist ?? '',
    year: edit.year ?? (album.year != null ? String(album.year) : ''),
    genre: edit.genre ?? namesText(album.genre ?? []),
    album_artistsText: albumArtistsText,
    album_artists: namesOf(albumArtistsText),
  }
}

function withField<K extends string>(
  fields: Partial<Record<K, string>>,
  field: K,
  value: string,
  original: string,
): Partial<Record<K, string>> {
  const next = { ...fields }
  if (value === original) delete next[field]
  else next[field] = value
  return next
}

/** The draft with one track field typed; typing a field back to what it would be unedited
 * forgets the edit. */
export function withTrackField(draft: EditsDraft, track: ReleaseTrack, field: TrackField, value: string): EditsDraft {
  const key = trackKey(track)
  const current = draft.tracks[key] ?? {}
  const { [field]: _, ...others } = current
  const original = shownTrack(track, { ...draft, tracks: { ...draft.tracks, [key]: others } })
  const originalText = field === 'artists' ? original.artistsText : original[field]
  const edit = withField(current, field, value, originalText)
  const tracks = { ...draft.tracks, [key]: edit }
  if (Object.keys(edit).length === 0) delete tracks[key]
  return { ...draft, tracks }
}

/** The draft with one album field typed; like `withTrackField`. */
export function withAlbumField(draft: EditsDraft, album: ReleaseAlbum, field: AlbumField, value: string): EditsDraft {
  const { [field]: _, ...others } = draft.album
  const original = shownAlbum(album, { ...draft, album: others })
  const originalText = field === 'album_artists' ? original.album_artistsText : original[field]
  return { ...draft, album: withField(draft.album, field, value, originalText) }
}

/** "2 tags edited": how many fields the user changed. */
export function editCount(draft: EditsDraft): number {
  return Object.keys(draft.album).length + Object.values(draft.tracks).reduce((n, t) => n + Object.keys(t).length, 0)
}

/** The band's "2 tags edited"; null with none. */
export function editCountText(count: number): string | null {
  if (count === 0) return null
  return `${count} ${count === 1 ? 'tag' : 'tags'} edited`
}

const LIST_FIELDS = new Set(['genre', 'album_artists', 'artists'])

function sent(field: string, text: string): string | number | string[] | null {
  if (LIST_FIELDS.has(field)) return namesOf(text)
  if (field === 'year') {
    const year = Number(text.trim())
    return text.trim() && Number.isInteger(year) ? year : null
  }
  return text.trim() || null
}

function typed(value: unknown): string | null {
  if (value === null || value === undefined) return null
  return Array.isArray(value) ? namesText(value as string[]) : String(value as string | number)
}

function sentFields(fields: Record<string, string | undefined>): Record<string, string | number | string[]> {
  const out: Record<string, string | number | string[]> = {}
  for (const [field, text] of Object.entries(fields)) {
    if (text === undefined) continue
    const value = sent(field, text)
    if (value !== null) out[field] = value
  }
  return out
}

/** What `editAlbumTags` stores. */
export function editsFromDraft(draft: EditsDraft): AlbumTagEdits {
  const tracks: AlbumTagEdits['tracks'] = {}
  for (const [key, fields] of Object.entries(draft.tracks)) {
    const edit = sentFields(fields)
    if (Object.keys(edit).length > 0) tracks[key] = edit
  }
  return { album: sentFields(draft.album), tracks }
}

function typedFields<K extends string>(fields: Partial<Record<K, unknown>>): Partial<Record<K, string>> {
  const out: Partial<Record<K, string>> = {}
  for (const [field, value] of Object.entries(fields) as [K, unknown][]) {
    const text = typed(value)
    if (text !== null) out[field] = text
  }
  return out
}

/** The stored edits (`IncomingAlbumDetail.tag_edits`) as the form holds them. */
export function draftFromEdits(edits: AlbumTagEdits): EditsDraft {
  const tracks: EditsDraft['tracks'] = {}
  for (const [key, fields] of Object.entries(edits.tracks)) {
    const edit = typedFields<TrackField>(fields)
    if (Object.keys(edit).length > 0) tracks[key] = edit
  }
  return { album: typedFields<AlbumField>(edits.album), tracks }
}

// --- Tag by hand ------------------------------------------------------------------------------

type HandRowDraft = { [K in keyof HandRow]: string }

/** Tag by hand's form as typed. */
export type HandDraft = {
  album: { album: string; album_artist: string; year: string; genre: string }
  rows: HandRowDraft[]
}

const text = (value: string | number | null) => (value === null ? '' : String(value))

export function handDraft(hand: HandTags): HandDraft {
  return {
    album: {
      album: text(hand.album.album),
      album_artist: text(hand.album.album_artist),
      year: text(hand.album.year),
      genre: namesText(hand.album.genre),
    },
    rows: hand.rows.map((row) => ({
      member_id: row.member_id,
      disc: text(row.disc),
      track: text(row.track),
      title: text(row.title),
      artist: text(row.artist),
      artists: namesText(row.artists),
    })),
  }
}

function whole(value: string): number | null {
  const n = Number(value.trim())
  return value.trim() && Number.isInteger(n) && n > 0 ? n : null
}

/** What `saveTagByHand` stores. */
export function handFromDraft(draft: HandDraft): HandTags {
  return {
    album: {
      album: draft.album.album.trim() || null,
      album_artist: draft.album.album_artist.trim() || null,
      year: whole(draft.album.year),
      genre: namesOf(draft.album.genre),
    },
    rows: draft.rows.map((row) => ({
      member_id: row.member_id,
      disc: whole(row.disc),
      track: whole(row.track),
      title: row.title.trim() || null,
      artist: row.artist.trim() || null,
      artists: namesOf(row.artists),
    })),
  }
}
