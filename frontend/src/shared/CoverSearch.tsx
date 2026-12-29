import { useState } from 'react'
import { coverCredit, coverSourceLabel, type CoverSearchAnswer, type LinkPick } from './covers'
import { CoverTile } from './CoverTile'
import { errorDetail } from './errorDetail'
import { BUTTON_PRIMARY, INPUT } from './controls'

type Props = {
  /** The starting query (e.g. album artist and album); the user can edit it before searching. */
  initialQuery: string
  /** The module's cover search endpoint. */
  search: (query: string) => Promise<CoverSearchAnswer>
  /** The link of the cover in use, so its tile shows as chosen; null without one. */
  chosenUrl: string | null
  /** The tile whose pick is in flight, if any (every tile waits while one is checked). */
  busyKey: string | null
  onPick: (key: string, pick: LinkPick) => void
}

type Found = CoverSearchAnswer & { query: string }

/**
 * A Change cover modal's cover search: album covers from iTunes, Deezer, the Cover Art Archive
 * and Discogs (only with a Discogs token), one tile each; a Discogs tile carries the credit its
 * terms ask for (`coverCredit`). A source that couldn't be searched is
 * named under the results, which still show the others'.
 */
export function CoverSearch({ initialQuery, search, chosenUrl, busyKey, onPick }: Props) {
  const [query, setQuery] = useState(initialQuery)
  const [searching, setSearching] = useState(false)
  const [found, setFound] = useState<Found | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function submit() {
    const q = query.trim()
    if (!q) return
    setSearching(true)
    setError(null)
    try {
      setFound({ query: q, ...(await search(q)) })
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setSearching(false)
    }
  }

  return (
    <section aria-label="Cover search" className="space-y-2">
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          void submit()
        }}
      >
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search iTunes/Deezer/Cover Art Archive for album covers…"
          aria-label="Cover search"
          className={`min-w-0 flex-1 ${INPUT}`}
        />
        <button type="submit" disabled={searching || !query.trim()} className={BUTTON_PRIMARY}>
          {searching ? 'Searching…' : 'Search covers'}
        </button>
      </form>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {found && (
        <>
          {found.results.length === 0 && (
            <p className="text-sm text-muted">No covers found for “{found.query}”.</p>
          )}
          {found.results.length > 0 && (
            <ul className="grid max-h-96 grid-cols-2 gap-2 overflow-y-auto sm:grid-cols-4">
              {found.results.map((result, i) => {
                const key = `search-${i}`
                const credit = coverCredit(result)
                return (
                  <li key={`${found.query}:${result.url}`} className="flex flex-col gap-1">
                    <CoverTile<LinkPick>
                      tile={{
                        key,
                        label: coverSourceLabel(result.source),
                        detail: [result.artist, result.album].filter(Boolean).join(' – ') || null,
                        url: result.url,
                        pick: { kind: 'url', url: result.url, source: result.source },
                        chosen: result.url === chosenUrl,
                      }}
                      busy={busyKey === key}
                      disabled={busyKey !== null}
                      onPick={(pick) => onPick(key, pick)}
                    />
                    {credit?.href ? (
                      // Outside the tile: a link can't sit inside its button. No nofollow
                      // (Discogs' terms).
                      <a
                        href={credit.href}
                        target="_blank"
                        rel="noopener"
                        className="truncate text-xs text-muted underline hover:text-fg"
                      >
                        {credit.text}
                      </a>
                    ) : (
                      credit && <span className="truncate text-xs text-muted">{credit.text}</span>
                    )}
                  </li>
                )
              })}
            </ul>
          )}
          {found.failed.length > 0 && (
            <p className="text-sm text-muted">Couldn’t search {found.failed.join(', ')} just now.</p>
          )}
        </>
      )}
    </section>
  )
}
