import type { ExistingAlbumTrack, TrackCandidate } from './api'

function trackLabel(t: { disc?: number | null; track?: number | null }, multiDisc: boolean): string {
  if (t.track == null) return '—'
  const num = String(t.track).padStart(2, '0')
  return multiDisc ? `${t.disc ?? 1}-${num}` : num
}

function sameSlot(t: ExistingAlbumTrack, candidate: TrackCandidate): boolean {
  return candidate.track != null && t.track === candidate.track && (t.disc ?? 1) === (candidate.disc ?? 1)
}

/** Tracks already in the selected Candidate's Existing album, so gaps and duplicates are visible,
 * plus a warning when the Candidate's track number is already taken there. */
export function ExistingAlbumDetails({ candidate }: { candidate: TrackCandidate | undefined }) {
  const tracks = candidate?.existing_album_tracks
  if (!candidate || !tracks) return null
  const multiDisc = tracks.some((t) => (t.disc ?? 1) !== 1) || (candidate.disc ?? 1) !== 1

  return (
    <section className="rounded border border-bear-brown-300 p-2 text-xs">
      <h3 className="mb-1 font-semibold">
        Already in <em>{candidate.album}</em> ({tracks.length} {tracks.length === 1 ? 'track' : 'tracks'})
      </h3>

      {candidate.track_number_taken && (
        <p
          role="alert"
          className="mb-2 rounded bg-red-100 px-2 py-1 font-semibold text-red-800 dark:bg-red-900/40 dark:text-red-300"
        >
          Track {trackLabel(candidate, multiDisc)} is already taken in this album.
        </p>
      )}

      <ol className="max-h-48 overflow-y-auto">
        {tracks.map((t) => {
          const clash = sameSlot(t, candidate)
          return (
            <li
              key={t.filename}
              title={t.filename}
              className={`flex gap-2 ${clash ? 'font-semibold text-red-800 dark:text-red-300' : ''}`}
            >
              <span className="w-10 shrink-0 text-right tabular-nums text-bear-brown-500 dark:text-bear-brown-300">
                {trackLabel(t, multiDisc)}
              </span>
              <span className="truncate">{t.title}</span>
            </li>
          )
        })}
      </ol>
    </section>
  )
}
