import type { LinkAllState, Proposal } from './api'
import { RELEASE_SOURCE_NAMES } from './releaseRows'

/** A Proposed Release's details under its title: date and source, how many identical editions
 * it stands for, and the Missing tracks linking it would add. */
export function proposalDetails(proposal: Proposal): string[] {
  const lines = [[proposal.date, proposal.source && RELEASE_SOURCE_NAMES[proposal.source]].filter(Boolean).join(' · ')]
  if (proposal.editions !== null && proposal.editions > 1) {
    lines.push(`1 of ${proposal.editions} identical editions`)
  }
  const missing = proposal.missing_count ?? 0
  if (missing > 0) lines.push(`+${missing} Missing ${missing === 1 ? 'track' : 'tracks'}`)
  return lines.filter(Boolean)
}

/** Link all's progress line while it runs. */
export function linkAllProgress(progress: LinkAllState['progress']): string {
  if (!progress || progress.total === null) return 'Linking albums…'
  const n = (v: number) => v.toLocaleString('en-US')
  return `Linking albums: ${n(progress.done)} / ${n(progress.total)}`
}

/** The albums "Link checked" links: confident proposals, pre-checked, less those unchecked. */
export function checkedForLink(albums: { id: number; proposal: Proposal | null }[], unchecked: Set<number>): number[] {
  return albums.filter((a) => a.proposal?.kind === 'confident' && !unchecked.has(a.id)).map((a) => a.id)
}
