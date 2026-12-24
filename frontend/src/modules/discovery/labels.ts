/** Discovery's words for a Playlist: its date, its title and its track counts. */

const WEEKLY_SERIES = ['weekly-exploration', 'weekly-jams']

function yearIn(date: Date, timeZone?: string): string {
  return new Intl.DateTimeFormat('en-US', { year: 'numeric', timeZone }).format(date)
}

/**
 * The day ListenBrainz made the Playlist ("Dec 16"; "Aug 24, 2025" in another year), in the
 * viewer's time zone: ListenBrainz makes a Playlist late the evening before the day its own
 * title names, in UTC. `timeZone` is for tests.
 */
export function cardDate(iso: string, now: Date = new Date(), timeZone?: string): string {
  const date = new Date(iso)
  const sameYear = yearIn(date, timeZone) === yearIn(now, timeZone)
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    year: sameYear ? undefined : 'numeric',
    timeZone,
  }).format(date)
}

/** "Weekly Exploration, week of Dec 21", "Daily Jams, Dec 22". */
export function playlistTitle(
  series: { series: string; name: string },
  iso: string,
  now: Date = new Date(),
  timeZone?: string,
): string {
  const day = cardDate(iso, now, timeZone)
  return WEEKLY_SERIES.includes(series.series) ? `${series.name}, week of ${day}` : `${series.name}, ${day}`
}

/** An album page's "12 of 15 in Library", counted from its rows. */
export function inLibraryOf(rows: { library_track_id: number | null }[]): string {
  const inLibrary = rows.filter((row) => row.library_track_id !== null).length
  return `${inLibrary} of ${rows.length} in Library`
}

/** "50 tracks", plus " · 12 in Library" once that's known. */
export function trackCounts(tracks: number, inLibrary?: number): string {
  const count = `${tracks} ${tracks === 1 ? 'track' : 'tracks'}`
  return inLibrary === undefined ? count : `${count} · ${inLibrary} in Library`
}

/** The confirm before deleting one Playlist, named by its title. */
export function deletePlaylistQuestion(title: string): string {
  return `Delete ${title}? This can't be undone.`
}

/** The confirm before a row's "Delete opened": "Delete 3 opened Daily Jams playlists? …". */
export function deleteOpenedQuestion(count: number, seriesName: string): string {
  return `Delete ${count} opened ${seriesName} ${count === 1 ? 'playlist' : 'playlists'}? This can't be undone.`
}
