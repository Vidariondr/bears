import type { ReactNode } from 'react'
import { trackLength } from '../../shared/trackLength'
import type { AlbumMember } from './api'
import { namesOf, type HandDraft } from './albumTagEdits'
import { ArtistCredit } from './ArtistCredit'
import { SEPARATE_PLACEHOLDER, TagInput } from './AlbumTagForm'

type Props = {
  draft: HandDraft
  members: AlbumMember[]
  onChange: (draft: HandDraft) => void
  /** The file opened inline, and how to open (or, with null, close) one. */
  openMemberId: string | null
  onOpen: (memberId: string | null) => void
  detail: (member: AlbumMember) => ReactNode
}

const ALBUM_FIELDS = [
  ['album', 'Album'],
  ['album_artist', 'Album artist'],
  ['year', 'Year'],
  ['genre', 'Genre'],
] as const

const ROW_FIELDS = [
  ['disc', 'Disc'],
  ['track', 'Track'],
  ['title', 'Title'],
  ['artist', 'Artist'],
  ['artists', 'Separate artists'],
] as const

/** Tag by hand: no Release, the album-wide fields and one row per file (disc, track number,
 * title, artist, Separate artists), each file opening inline like on a Release's track. */
export function HandTagForm({ draft, members, onChange, openMemberId, onOpen, detail }: Props) {
  const byId = new Map(members.map((m) => [m.id, m]))
  const setRow = (index: number, field: (typeof ROW_FIELDS)[number][0], value: string) =>
    onChange({ ...draft, rows: draft.rows.map((row, i) => (i === index ? { ...row, [field]: value } : row)) })
  return (
    <section aria-label="Tracks" data-tag-by-hand-form="" className="min-w-0 space-y-2">
      <h3 className="text-sm font-semibold">Tracks · Tag by hand</h3>
      <div className="space-y-1 rounded border border-line p-2">
        {ALBUM_FIELDS.map(([field, label]) => (
          <TagInput
            key={field}
            label={label}
            value={draft.album[field]}
            inputMode={field === 'year' ? 'numeric' : undefined}
            onChange={(value) => onChange({ ...draft, album: { ...draft.album, [field]: value } })}
          />
        ))}
      </div>
      <ol className="divide-y divide-line rounded border border-line">
        {draft.rows.map((row, index) => {
          const member = byId.get(row.member_id)
          if (!member) return null
          const open = openMemberId === member.id
          return (
            <li key={row.member_id} data-hand-row={member.file_name} className="space-y-1 px-2 py-1.5">
              <button
                type="button"
                data-album-file={member.file_name}
                aria-expanded={open}
                onClick={() => onOpen(open ? null : member.id)}
                className={`flex w-full items-baseline gap-2 rounded text-left text-xs text-muted hover:bg-fg/5 ${open ? 'bg-fg/10' : ''}`}
              >
                <span className="min-w-0 flex-1 break-words">{member.file_name}</span>
                <span className="shrink-0 tabular-nums">{trackLength(member.length)}</span>
              </button>
              {ROW_FIELDS.map(([field, label]) => (
                <TagInput
                  key={field}
                  label={label}
                  value={row[field]}
                  inputMode={field === 'disc' || field === 'track' ? 'numeric' : undefined}
                  placeholder={field === 'artists' ? SEPARATE_PLACEHOLDER : undefined}
                  onChange={(value) => setRow(index, field, value)}
                />
              ))}
              <p className="pl-26 text-xs text-muted">
                <ArtistCredit display={row.artist || null} separate={namesOf(row.artists)} />
              </p>
              {open && detail(member)}
            </li>
          )
        })}
      </ol>
    </section>
  )
}
