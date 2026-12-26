import { useState } from 'react'
import type { TrackCandidate } from './api'
import { CoverArt } from '../../shared/CoverArt'
import { ArtistCredit } from './ArtistCredit'
import { libraryFitText } from './libraryFit'
import { audioChange, replacementText } from './replacement'
import { BUTTON_PRIMARY, INPUT } from './tagFields'

type Props = {
  candidates: TrackCandidate[]
  /** The selected Candidate's id. */
  selectedId: string | null
  onSelect: (id: string) => void
  onSearch: (query: string) => Promise<void>
  busy: boolean
}

/** Prominent marker that Accepting this Candidate would add to an Existing album. */
function ExistingAlbumBadge({ candidate }: { candidate: TrackCandidate }) {
  const count = candidate.existing_album_track_count
  const already = count != null ? ` (${count} ${count === 1 ? 'track' : 'tracks'} already)` : ''
  return (
    <span
      className="mt-1 inline-flex max-w-full items-center gap-1 rounded-full bg-fg/10 px-2 py-0.5 text-xs font-semibold text-fg"
      title="This Candidate's album folder already exists in your library"
    >
      <span aria-hidden="true">★</span>
      <span className="truncate">
        Adds to <em>{candidate.album}</em>
        {already}
      </span>
    </span>
  )
}

/** What a Library Candidate does to its album: fills a Missing track, or duplicates one; one
 * joining an album by name says what name the track came with instead. */
function LibraryFitBadge({ candidate }: { candidate: TrackCandidate }) {
  const fit = candidate.library_fit
  if (!fit) return null
  if (fit.kind === 'joins') {
    return <span className="mt-1 block truncate text-xs text-muted">{libraryFitText(fit)}</span>
  }
  const duplicate = fit.kind === 'duplicate'
  return (
    <span
      className={`mt-1 inline-flex max-w-full items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold ${
        duplicate ? 'bg-fg/10 text-muted' : 'bg-accent/20 text-fg'
      }`}
      title={
        duplicate
          ? "Reject this one if you don't need it twice, or Accept it to replace the one you have."
          : 'Accepting it adds the missing track to this album in your Library'
      }
    >
      <span aria-hidden="true">{duplicate ? '=' : '+'}</span>
      <span className="truncate">{libraryFitText(fit)}</span>
      {fit.length_differs && <LengthWarning />}
    </span>
  )
}

/** Over 3 s off: the download may not be the version asked for. */
function LengthWarning() {
  return <span className="shrink-0 text-danger">· likely a different version</span>
}

/** A Replacement Candidate's old → new audio (format, bitrate, length). */
function ReplacementBadge({ candidate }: { candidate: TrackCandidate }) {
  const replacement = candidate.replacement
  if (!replacement) return null
  return (
    <span
      className="mt-1 inline-flex max-w-full items-center gap-1 rounded-full bg-accent/20 px-2 py-0.5 text-xs font-semibold text-fg"
      title="Accepting it replaces the Library track's audio and keeps its tags (Undo in the Library's Recent edits)"
    >
      <span aria-hidden="true">↻</span>
      <span className="truncate">{audioChange(replacement)}</span>
      {replacement.length_differs && <LengthWarning />}
    </span>
  )
}

function CandidateRow({
  candidate,
  selected,
  onClick,
}: {
  candidate: TrackCandidate
  selected: boolean
  onClick: () => void
}) {
  const meta = [
    candidate.year != null ? String(candidate.year) : null,
    candidate.release_type ?? null,
    candidate.album_comment ?? null,
    candidate.track != null ? `track ${candidate.track}` : null,
  ]
    .filter(Boolean)
    .join(' · ')
  const title = candidate.title ?? '?'
  const replacement = candidate.replacement
  const fromLibrary = candidate.library_fit != null || replacement != null
  const album = replacement
    ? replacementText(replacement)
    : fromLibrary
      ? `Into ${candidate.album ?? '?'} (your Library)`
      : (candidate.album ?? 'no album')
  const detail = [album, meta].filter(Boolean).join(' · ')
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={selected}
      className={`flex w-full items-center gap-2 px-2 py-1.5 text-left focus-visible:-outline-offset-2 ${
        selected
          ? 'bg-fg/10 shadow-[inset_3px_0_0_var(--color-accent)]'
          : 'hover:bg-fg/5'
      }`}
    >
      <CoverArt url={candidate.cover_url} />
      {/* Each line stays one line, so it shows in full on hover. */}
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-semibold" title={title} data-candidate-title>
          {title}
        </span>
        <span className="block truncate text-xs">
          {candidate.artist ? (
            <ArtistCredit display={candidate.artist} separate={candidate.artists ?? []} />
          ) : (
            <span className="text-muted">?</span>
          )}
        </span>
        <span className="block truncate text-xs text-muted" title={detail}>
          {detail}
        </span>
        {replacement ? (
          <ReplacementBadge candidate={candidate} />
        ) : fromLibrary ? (
          <LibraryFitBadge candidate={candidate} />
        ) : (
          candidate.fits_existing_album && <ExistingAlbumBadge candidate={candidate} />
        )}
      </span>
      <span className="shrink-0 text-right text-xs text-muted">
        <span className="block">{fromLibrary ? 'your Library' : candidate.source}</span>
        {!fromLibrary && <span className="block">{Math.round(candidate.confidence * 100)}%</span>}
      </span>
    </button>
  )
}

/**
 * Scrollable list of Candidates with a manual search box at the bottom, in server order; a
 * Candidate is selected (and accepted) by its id, never its position.
 */
export function CandidateList({ candidates, selectedId, onSelect, onSearch, busy }: Props) {
  const [query, setQuery] = useState('')

  async function submit() {
    const q = query.trim()
    if (!q || busy) return
    await onSearch(q)
  }

  return (
    <div className="rounded border border-line">
      <ul className="max-h-80 divide-y divide-line overflow-y-auto ">
        {candidates.map((candidate) => (
          <li key={candidate.id}>
            <CandidateRow
              candidate={candidate}
              selected={candidate.id === selectedId}
              onClick={() => onSelect(candidate.id)}
            />
          </li>
        ))}
        {candidates.length === 0 && <li className="px-2 py-1.5 text-sm text-muted">No Candidates.</li>}
      </ul>
      <form
        className="flex gap-2 border-t border-line p-2"
        onSubmit={(e) => {
          e.preventDefault()
          void submit()
        }}
      >
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search iTunes/Deezer/MusicBrainz for more Candidates…"
          className={`min-w-0 flex-1 ${INPUT}`}
        />
        <button type="submit" disabled={busy || !query.trim()} className={BUTTON_PRIMARY}>
          {busy ? 'Searching…' : 'Search'}
        </button>
      </form>
    </div>
  )
}
