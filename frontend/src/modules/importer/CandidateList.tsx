import { useState } from 'react'
import type { TrackCandidate } from './api'
import { CoverArt } from './CoverArt'
import { BUTTON_PRIMARY, INPUT } from './tagFields'

type Props = {
  candidates: TrackCandidate[]
  selectedIndex: number
  onSelect: (index: number) => void
  onSearch: (query: string) => Promise<void>
  busy: boolean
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
    candidate.track != null ? `track ${candidate.track}` : null,
  ]
    .filter(Boolean)
    .join(' · ')
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={selected}
      className={`flex w-full items-center gap-2 px-2 py-1.5 text-left ${
        selected
          ? 'bg-bear-yellow-100 dark:bg-bear-brown-700'
          : 'hover:bg-bear-brown-100 dark:hover:bg-bear-brown-700/50'
      }`}
    >
      <CoverArt url={candidate.cover_url} />
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm">
          {candidate.title ?? '?'} <span className="text-bear-brown-500 dark:text-bear-brown-300">— {candidate.artist ?? '?'}</span>
        </span>
        <span className="block truncate text-xs text-bear-brown-500 dark:text-bear-brown-300">
          {candidate.album ?? 'no album'}
          {meta && ` · ${meta}`}
        </span>
        {/* Ticket 08: Existing album badge goes here. */}
      </span>
      <span className="shrink-0 text-right text-xs text-bear-brown-500 dark:text-bear-brown-300">
        <span className="block">{candidate.source}</span>
        <span className="block">{Math.round(candidate.confidence * 100)}%</span>
      </span>
    </button>
  )
}

/**
 * Scrollable list of Candidates with a manual search box at the bottom. The list is
 * append-only (Accept indexes into it by position), so it is rendered in server order.
 */
export function CandidateList({ candidates, selectedIndex, onSelect, onSearch, busy }: Props) {
  const [query, setQuery] = useState('')

  async function submit() {
    const q = query.trim()
    if (!q || busy) return
    await onSearch(q)
  }

  return (
    <div className="rounded border border-bear-brown-300">
      <ul className="max-h-80 divide-y divide-bear-brown-100 overflow-y-auto dark:divide-bear-brown-700">
        {candidates.map((candidate, i) => (
          <li key={i}>
            <CandidateRow candidate={candidate} selected={i === selectedIndex} onClick={() => onSelect(i)} />
          </li>
        ))}
        {candidates.length === 0 && <li className="px-2 py-1.5 text-sm text-bear-brown-300">No Candidates.</li>}
      </ul>
      <form
        className="flex gap-2 border-t border-bear-brown-300 p-2"
        onSubmit={(e) => {
          e.preventDefault()
          submit()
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
