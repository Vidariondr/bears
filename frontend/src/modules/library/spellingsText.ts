/** The Library's line for artists Spelled two ways: "3 artists are spelled two ways". */
export function spellingsLine(groups: number): string {
  return groups === 1 ? '1 artist is spelled two ways' : `${groups} artists are spelled two ways`
}

/** One spelling in its row: "All-4-One · 12 tracks". */
export function spellingText(spelling: { name: string; tracks: number }): string {
  return `${spelling.name} · ${spelling.tracks} ${spelling.tracks === 1 ? 'track' : 'tracks'}`
}

/** Use this spelling on `keep`: Rename artist renames every other spelling onto it in one edit. */
export function renameOnto(spellings: string[], keep: string): { name: string; also: string[]; newName: string } {
  const [name, ...also] = spellings.filter((s) => s !== keep)
  return { name, also, newName: keep }
}
