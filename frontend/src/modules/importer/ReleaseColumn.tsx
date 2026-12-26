import { useState } from 'react'
import { CoverArt } from '../../shared/CoverArt'
import { searchAlbumReleases, type AlbumCandidate, type IncomingAlbumDetail } from './api'
import { filesText, releaseLine } from './albumPanel'
import { BUTTON_PRIMARY, INPUT } from './tagFields'

type Props = {
  album: IncomingAlbumDetail
  /** The album Candidate being chosen right now (its tracklist loading). */
  choosing: string | null
  onChoose: (candidate: AlbumCandidate) => void
  /** Tag by hand: no Release, a hand-filled form. */
  onTagByHand: () => void
}

/** The album panel's Release column: the album Candidates, best first, the chosen one marked;
 * then a search box for another Release (a pasted link, "Artist - Album", or an album name). */
export function ReleaseColumn({ album, choosing, onChoose, onTagByHand }: Props) {
  const [query, setQuery] = useState('')
  const [searching, setSearching] = useState(false)
  const [found, setFound] = useState<AlbumCandidate[] | null>(null)
  const [failed, setFailed] = useState<string[]>([])

  async function search() {
    const q = query.trim()
    if (!q || searching) return
    setSearching(true)
    try {
      const answer = await searchAlbumReleases(album.id, q)
      setFound(answer.results)
      setFailed(answer.failed)
    } catch (err) {
      setFound([])
      setFailed([err instanceof Error ? err.message : String(err)])
    } finally {
      setSearching(false)
    }
  }

  const rows = (candidates: AlbumCandidate[]) => (
    <ul className="divide-y divide-line">
      {candidates.map((candidate) => (
        <li key={candidate.id}>
          <AlbumCandidateRow
            candidate={candidate}
            total={album.total}
            chosen={candidate.id === album.chosen_id}
            loading={candidate.id === choosing}
            onClick={() => onChoose(candidate)}
          />
        </li>
      ))}
    </ul>
  )
  const failures = [...album.search_failed, ...failed]
  return (
    <section aria-label="Release" className="min-w-0 space-y-2">
      <h3 className="text-sm font-semibold">Release</h3>
      <div className="overflow-hidden rounded border border-line">
        {album.candidates.length > 0 ? (
          rows(album.candidates)
        ) : (
          <p className="px-2 py-1.5 text-sm text-muted">No Release found for these files yet.</p>
        )}
        <button
          type="button"
          onClick={onTagByHand}
          aria-pressed={album.tag_by_hand !== null}
          data-tag-by-hand=""
          className={`block w-full border-t border-line px-2 py-1.5 text-left text-sm focus-visible:-outline-offset-2 ${
            album.tag_by_hand !== null ? 'bg-fg/10 shadow-[inset_3px_0_0_var(--color-accent)]' : 'hover:bg-fg/5'
          }`}
        >
          Tag by hand
          <span className="block text-xs text-muted">No Release fits: fill in every tag yourself</span>
        </button>
        <form
          className="flex gap-2 border-t border-line p-2"
          onSubmit={(e) => {
            e.preventDefault()
            void search()
          }}
        >
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            aria-label="Search for a Release"
            placeholder="Artist - Album, or a MusicBrainz/Deezer link…"
            className={`min-w-0 flex-1 ${INPUT}`}
          />
          <button type="submit" disabled={searching || !query.trim()} className={BUTTON_PRIMARY}>
            {searching ? 'Searching…' : 'Search'}
          </button>
        </form>
        {found !== null && (
          <div className="border-t border-line" data-release-search-results="">
            <p className="bg-fg/5 px-2 py-1 text-xs font-semibold text-muted">Search results</p>
            {found.length > 0 ? rows(found) : <p className="px-2 py-1.5 text-sm text-muted">Nothing found.</p>}
          </div>
        )}
      </div>
      {failures.map((text) => (
        <p key={text} className="text-xs text-warning">
          {text}
        </p>
      ))}
    </section>
  )
}

type RowProps = {
  candidate: AlbumCandidate
  total: number
  chosen: boolean
  loading: boolean
  onClick: () => void
}

/** One album Candidate: cover, album (or "Into X (your Library)"), year · type · country ·
 * track count · source, and how many of the files it holds. */
export function AlbumCandidateRow({ candidate, total, chosen, loading, onClick }: RowProps) {
  const name = candidate.album ?? '?'
  const title = candidate.source === 'library' ? `Into ${name} (your Library)` : name
  const line = releaseLine(candidate)
  const files = filesText(candidate.held, total)
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={chosen}
      data-album-candidate={candidate.id}
      className={`flex w-full items-center gap-2 px-2 py-1.5 text-left focus-visible:-outline-offset-2 ${
        chosen ? 'bg-fg/10 shadow-[inset_3px_0_0_var(--color-accent)]' : 'hover:bg-fg/5'
      }`}
    >
      <CoverArt url={candidate.cover_url} />
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm" title={title}>
          {title}
          {candidate.album_artist && <span className="text-muted"> — {candidate.album_artist}</span>}
        </span>
        <span className="block truncate text-xs text-muted" title={line}>
          {line}
        </span>
      </span>
      <span className="shrink-0 text-right text-xs text-muted">{loading ? 'Loading…' : files}</span>
    </button>
  )
}
