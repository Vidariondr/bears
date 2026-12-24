/** The artist page's discography groups, in this order, by Deezer's `record_type`. Anything else
 * (`compile`) has no group. */
const GROUPS = [
  { recordType: 'album', title: 'Albums' },
  { recordType: 'ep', title: 'EPs' },
  { recordType: 'single', title: 'Singles' },
] as const

/** An artist's releases grouped into Albums, EPs and Singles, each keeping the releases' order
 * (newest first, as the server sends them); a group with no releases is left out. */
export function discographyGroups<T extends { record_type: string | null }>(
  releases: T[],
): { recordType: string; title: string; releases: T[] }[] {
  return GROUPS.map((group) => ({ ...group, releases: releases.filter((r) => r.record_type === group.recordType) })).filter(
    (group) => group.releases.length > 0,
  )
}
