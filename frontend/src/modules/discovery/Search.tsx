import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from '../../shared/controls'
import { FloatingPlayer } from '../../shared/FloatingPlayer'
import { downloadSearchTracks, searchDeezer, type SearchResults as Results } from './api'
import { withRequests } from './picks'
import { AlbumCard, ArtistCard, CardGroup } from './SearchCards'
import { searchRow } from './searchRow'
import { searchPath } from './searchUrl'
import { DownloadBar, TrackTable, useTrackPicks, useTrackPreview, type TrackPicks, type TrackRow } from './TrackRows'

// How many tracks show before "Show more".
const TRACKS_SHOWN = 8

/**
 * Discovery's Search box: Enter or the button searches (never as you type) by opening the
 * results URL; emptying the box goes back to the Discovery home. Give it a key that changes
 * with the query (not the same key as its sibling `SearchResults`) so it holds the current
 * query when the URL changes.
 */
export function SearchBox({ query }: { query: string }) {
  const navigate = useNavigate()
  const [text, setText] = useState(query)

  function submit(event: FormEvent) {
    event.preventDefault()
    const path = searchPath(text)
    if (path !== null) void navigate(path)
  }

  function change(value: string) {
    setText(value)
    if (value === '' && query !== '') void navigate('/discovery')
  }

  return (
    <form role="search" className="mb-6 flex w-full max-w-xl items-center gap-2" onSubmit={submit}>
      <input
        type="search"
        aria-label="Search"
        placeholder="Search artists, albums, tracks"
        className={`${INPUT} w-full px-2 py-1.5`}
        value={text}
        onChange={(event) => change(event.target.value)}
      />
      <button type="submit" className={`${BUTTON_PRIMARY} py-1.5`}>
        Search
      </button>
    </form>
  )
}

/** A Search's results, in place of the Playlist shelves. Give it a key that changes with the query. */
export function SearchResults({ query }: { query: string }) {
  const [results, setResults] = useState<Results | null>(null)
  const [failed, setFailed] = useState(false)
  // Bumped by "Try again" to ask Deezer once more.
  const [attempt, setAttempt] = useState(0)
  const preview = useTrackPreview()
  const rows = results === null ? [] : results.tracks.map((track) => searchRow(track, query))
  const picks = useTrackPicks(results === null ? null : `search-${query}`, rows, async (keys) => {
    const requested = await downloadSearchTracks(keys.map(Number))
    setResults((shown) => shown && { ...shown, tracks: withRequests(shown.tracks, requested) })
  })
  const canPick = results?.downloads_available ?? false

  useEffect(() => {
    let current = true
    searchDeezer(query)
      .then((found) => current && setResults(found))
      .catch(() => current && setFailed(true))
    return () => {
      current = false
    }
  }, [query, attempt])

  function tryAgain() {
    setFailed(false)
    setAttempt((n) => n + 1)
  }

  if (failed) {
    return (
      <div role="alert" className="flex flex-wrap items-center gap-3 rounded border border-warning/50 bg-warning/10 p-3 text-sm">
        Couldn't reach Deezer.
        <button type="button" className={BUTTON_SECONDARY} onClick={tryAgain}>
          Try again
        </button>
      </div>
    )
  }
  if (results === null) return <p className="text-sm text-muted">Searching…</p>
  if (results.artists.length === 0 && results.albums.length === 0 && results.tracks.length === 0) {
    return <p className="text-muted">Nothing found for ‘{query}’.</p>
  }

  return (
    <div className={preview.player ? 'pb-36 md:pb-28' : ''}>
      {results.artists.length > 0 && (
        <CardGroup
          id="search-artists"
          title="Artists"
          items={results.artists}
          card={(artist) => <ArtistCard key={artist.deezer_id} artist={artist} query={query} />}
        />
      )}
      {results.albums.length > 0 && (
        <CardGroup
          id="search-albums"
          title="Albums"
          items={results.albums}
          card={(album) => <AlbumCard key={album.deezer_id} album={album} query={query} sub={album.artist.name} />}
        />
      )}
      {rows.length > 0 && <TracksGroup rows={rows} preview={preview} picks={canPick ? picks : null} />}
      {canPick && picks.picked.size > 0 && <DownloadBar picks={picks} />}
      {preview.player && <FloatingPlayer track={preview.player} onClose={preview.close} />}
    </div>
  )
}

function TracksGroup({
  rows,
  preview,
  picks,
}: {
  rows: TrackRow[]
  preview: ReturnType<typeof useTrackPreview>
  picks: TrackPicks | null
}) {
  const [more, setMore] = useState(false)
  return (
    <section aria-labelledby="search-tracks" className="mb-6">
      <div className="mb-1 flex items-baseline justify-between">
        <h2 id="search-tracks" className="text-lg font-semibold">
          Tracks
        </h2>
        {rows.length > TRACKS_SHOWN && (
          <button type="button" className="text-xs text-muted hover:text-fg" onClick={() => setMore((open) => !open)}>
            {more ? 'Show less' : 'Show more'}
          </button>
        )}
      </div>
      <TrackTable rows={more ? rows : rows.slice(0, TRACKS_SHOWN)} preview={preview} picks={picks} empty="No tracks." />
    </section>
  )
}
