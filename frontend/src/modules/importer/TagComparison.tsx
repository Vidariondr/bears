import type { TagsOverride, TrackCandidate } from './api'
import { splitArtists, useArtistSplitRules, type ArtistPart } from './artistSplit'
import { FIELD_MAP } from './tagFields'

/** Which Separate artists go with each artist field. */
const SEPARATE_ARTISTS = { artist: 'artists', album_artist: 'album_artists' } as const

/** Current tags in the file next to what accepting `candidate` will write, with the manual-edit
 * form's `override` while it's open. The Proposed artists show as one outlined pill per artist
 * Navidrome will create. */
export function TagComparison({
  existingTags,
  candidate,
  override,
}: {
  existingTags: Record<string, string | number | string[]>
  candidate: TrackCandidate | undefined
  override?: TagsOverride | null
}) {
  const rules = useArtistSplitRules()
  const proposedTags = override ? { ...candidate, ...override } : candidate
  return (
    <table className="w-full table-fixed text-xs">
      <thead>
        <tr className="text-muted">
          <th className="w-24 text-left font-normal">Field</th>
          <th className="text-left font-normal">Current (in file)</th>
          <th className="text-left font-normal">Proposed (on Accept)</th>
        </tr>
      </thead>
      <tbody>
        {FIELD_MAP.map(({ label, candidateKey }) => {
          const currentRaw = existingTags[candidateKey]
          const current = currentRaw != null ? String(currentRaw) : '—'
          const proposedRaw = proposedTags?.[candidateKey]
          const proposed = proposedRaw != null && proposedRaw !== '' ? String(proposedRaw) : '—'
          const willChange = proposed !== '—' && proposed !== current
          const listKey = candidateKey in SEPARATE_ARTISTS ? SEPARATE_ARTISTS[candidateKey as keyof typeof SEPARATE_ARTISTS] : null
          const separate = listKey ? (proposedTags?.[listKey] ?? []) : []
          // A list needs no split rules, so its pills show even before they've loaded.
          const split =
            listKey && (rules || separate.length > 0)
              ? splitArtists(proposed === '—' ? '' : proposed, separate, rules ?? [])
              : null
          return (
            <tr key={label}>
              <td className="pr-2 text-muted">{label}</td>
              <td className="truncate pr-2">{current}</td>
              <td className={`${split ? '' : 'truncate'} ${willChange ? 'font-semibold' : 'text-muted'}`}>
                {split === null ? (
                  proposed
                ) : split.kind === 'inline' ? (
                  <ArtistPills parts={split.parts} />
                ) : (
                  <>
                    <span className="block break-words">{split.display}</span>
                    <span className="mt-0.5 block">
                      <ArtistPills parts={split.artists.map((artist) => ({ artist }))} />
                    </span>
                  </>
                )}
              </td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

function ArtistPills({ parts }: { parts: ArtistPart[] }) {
  const count = parts.filter((part) => 'artist' in part).length
  return (
    <span
      role="list"
      aria-label={count === 1 ? 'One artist in Navidrome' : `${count} artists in Navidrome`}
      className="flex flex-wrap items-center gap-1"
    >
      {parts.map((part, i) =>
        'artist' in part ? (
          <span key={i} role="listitem" className="rounded-full border border-line px-1.5 break-all">
            {part.artist}
          </span>
        ) : (
          <span key={i} aria-hidden className="font-normal text-muted">
            {part.join}
          </span>
        ),
      )}
    </span>
  )
}
