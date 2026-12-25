import type { TagsOverride, TrackCandidate } from './api'
import { ArtistCredit } from './ArtistCredit'
import { creditTooltip } from './artistCredit'
import { splitArtists, useArtistSplitRules } from './artistSplit'
import { FIELD_MAP, proposedCell } from './tagFields'

/** Which Separate artists go with each artist field. */
const SEPARATE_ARTISTS = { artist: 'artists', album_artist: 'album_artists' } as const

/** Below `sm`, a value cell is one line of its field's block: an "In the file"/"Will be" label,
 * then the value. */
const PHONE_LINE = 'max-sm:grid max-sm:grid-cols-[4.5rem_minmax(0,1fr)] max-sm:pl-2'
const PHONE_LABEL = 'font-normal text-muted sm:hidden'

/** The tags in the file next to what accepting `candidate` will write ("In the file | Will be"),
 * with the Edit tags form's `override` while it's open. A Will be artist credit highlights each
 * artist Navidrome will create (`ArtistCredit`); when the names aren't in the credit, a line under
 * it names them.
 *
 * Every value wraps in full, breaking inside a word when it has to, so the user can judge a long
 * Proposed value before accepting it. From the `sm` breakpoint up it's a three-column table;
 * below it each field is a block, its Current and Proposed lines one under the other. */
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
    <table aria-label="Tag changes" className="w-full table-fixed text-xs max-sm:block">
      <thead className="max-sm:hidden">
        <tr className="text-muted">
          <th className="w-24 text-left font-normal">Field</th>
          <th className="text-left font-normal">In the file</th>
          <th className="text-left font-normal">Will be</th>
        </tr>
      </thead>
      <tbody className="max-sm:block max-sm:divide-y max-sm:divide-line">
        {FIELD_MAP.map(({ label, candidateKey }) => {
          const currentRaw = existingTags[candidateKey]
          const current = currentRaw != null ? String(currentRaw) : '—'
          const proposedRaw = proposedTags?.[candidateKey]
          const written = proposedRaw != null && proposedRaw !== '' ? String(proposedRaw) : null
          const { text: proposed, style } = proposedCell(existingTags, proposedTags, candidateKey)
          const willChange = style === 'changed'
          const listKey = candidateKey in SEPARATE_ARTISTS ? SEPARATE_ARTISTS[candidateKey as keyof typeof SEPARATE_ARTISTS] : null
          const separate = listKey ? (proposedTags?.[listKey] ?? []) : []
          // A list needs no split rules, so its artists show even before they've loaded. A value
          // kept from the file shows as it is, marked "kept", not highlighted.
          const split =
            listKey && (rules || separate.length > 0) && (written !== null || proposed === '—')
              ? splitArtists(written ?? '', separate, rules ?? [])
              : null
          return (
            <tr key={label} className="align-top max-sm:block max-sm:py-1.5">
              <th scope="row" className="pr-2 text-left font-normal text-muted max-sm:block">
                {label}
              </th>
              <td data-tag-current className={`pr-2 wrap-anywhere ${PHONE_LINE}`}>
                <span className={PHONE_LABEL}>In the file</span>
                <span>{current}</span>
              </td>
              <td
                data-tag-proposed
                className={`wrap-anywhere ${PHONE_LINE} ${willChange ? 'font-semibold' : 'text-muted'}`}
              >
                <span className={PHONE_LABEL}>Will be</span>
                <span className="min-w-0">
                  {split === null ? (
                    proposed
                  ) : split.kind === 'inline' ? (
                    <ArtistCredit display={written ?? ''} separate={separate} />
                  ) : (
                    <>
                      <span className="block">{split.display}</span>
                      <span className="mt-0.5 block font-normal text-muted">
                        {creditTooltip(split.display, separate, rules ?? [])}
                      </span>
                    </>
                  )}
                </span>
              </td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}
