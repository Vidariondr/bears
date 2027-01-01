import { AlbumComment } from '../../shared/AlbumComment'
import type { TrackCandidate } from './api'
import { existingAlbumRows } from './existingAlbum'

/** The selected Candidate's Existing album as a numbered tracklist, so gaps and duplicates are
 * visible: the slot this track would fill marked ("5. Levitating would go here"), or a warning
 * and the clashing track flagged when its number is already taken. */
export function ExistingAlbumDetails({ candidate }: { candidate: TrackCandidate | undefined }) {
  const tracks = candidate?.existing_album_tracks
  if (!candidate || !tracks) return null
  const rows = existingAlbumRows(tracks, candidate)
  const clash = rows.find((r) => r.kind === 'clash')

  return (
    <section aria-label="Existing album" className="rounded border border-line p-2 text-xs">
      <h3 className="mb-1 font-semibold">
        Already in <em>{candidate.album}</em>
        <AlbumComment comment={candidate.existing_album_comment} /> ({tracks.length} {tracks.length === 1 ? 'track' : 'tracks'})
      </h3>

      {candidate.track_number_taken && (
        <p role="alert" className="mb-2 rounded bg-danger/10 px-2 py-1 font-semibold text-danger">
          Track {clash?.label ?? candidate.track} is already taken in this album.
        </p>
      )}

      {candidate.disc_warning && (
        <p role="status" className="mb-2 rounded bg-warning/10 px-2 py-1 text-fg">
          {candidate.disc_warning}
        </p>
      )}

      <ol className="max-h-48 overflow-y-auto">
        {rows.map((row) => (
          <li
            key={row.key}
            title={row.filename}
            data-existing-slot={row.kind === 'slot' || undefined}
            className={`flex gap-1 ${
              row.kind === 'clash' ? 'font-semibold text-danger' : row.kind === 'slot' ? 'font-semibold text-success' : ''
            }`}
          >
            <span className="w-8 shrink-0 text-right tabular-nums text-muted">{row.label}.</span>
            <span className="truncate">{row.title}</span>
          </li>
        ))}
      </ol>
    </section>
  )
}
