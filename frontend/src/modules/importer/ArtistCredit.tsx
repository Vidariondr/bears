import { creditParts, creditTooltip } from './artistCredit'
import { useArtistSplitRules } from './artistSplit'

type Props = {
  /** The credit as written: "Kavinsky & Lovefoxxx". */
  display: string | null
  /** Its Separate artists, when the source names them; empty: Navidrome's split rules apply. */
  separate?: string[]
  className?: string
}

/** An artist credit written once, with each artist Navidrome will create highlighted inside it:
 * "[Kavinsky] & [Lovefoxxx]" is two artists, "[Kavinsky & Lovefoxxx]" one. The tooltip spells
 * it out. Shared by the album panel's band and tracklist and the single-track panel. */
export function ArtistCredit({ display, separate = [], className = '' }: Props) {
  const rules = useArtistSplitRules() ?? []
  if (!display) return null
  const tooltip = creditTooltip(display, separate, rules) ?? undefined
  return (
    <span title={tooltip} aria-label={tooltip ? `${display} (${tooltip})` : undefined} className={className} data-artist-credit="">
      {creditParts(display, separate, rules).map((part, i) =>
        part.artist ? (
          <span key={i} data-credit-artist="" className="rounded bg-fg/10 px-0.5">
            {part.text}
          </span>
        ) : (
          <span key={i}>{part.text}</span>
        ),
      )}
    </span>
  )
}
