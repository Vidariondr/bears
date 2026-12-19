/** The Gather preview's headline: "Move 3 tracks from 2 folders into Pixies/Doolittle". */
export function gatherHeadline(tracks: number, folders: number, into: string): string {
  const what = tracks === 1 ? '1 track' : `${tracks} tracks`
  const from = folders === 1 ? '1 folder' : `${folders} folders`
  return `Move ${what} from ${from} into ${into}`
}
