import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'
import { BUTTON_PRIMARY, INPUT } from '../../shared/controls'
import { FloatingPlayer } from '../../shared/FloatingPlayer'
import { downloadSearchTracks, searchDeezer } from './api'
import { withRequests } from './picks'
import { AlbumCard, ArtistCard, CardGroup } from './SearchCards'
import { DeezerUnreachable, useDeezerPage } from './SearchPage'
import { searchRow } from './searchRow'
import { artistPath, searchPath } from './searchUrl'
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
  const { page: results, setPage: setResults, failed, tryAgain } = useDeezerPage(query, searchDeezer)
  const preview = useTrackPreview()
  const rows = results === null ? [] : results.tracks.map((track) => searchRow(track, query))
  const picks = useTrackPicks(results === null ? null : `search-${query}`, rows, async (keys) => {
    const requested = await downloadSearchTracks(keys.map(Number))
    setResults((shown) => shown && { ...shown, tracks: withRequests(shown.tracks, requested) })
  })
  const canPick = results?.downloads_available ?? false

  if (failed) return <DeezerUnreachable onTryAgain={tryAgain} />
  if (results === null) return <p className="text-sm text-muted">Searching…</p>
  if (results.artists.length === 0 && results.albums.length === 0 && results.tracks.length === 0) {
    return <p className="text-muted">Nothing found for '{query}'.</p>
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
          card={(album) => (
            <AlbumCard
              key={album.deezer_id}
              album={album}
              query={query}
              sub={album.artist.name}
              subHref={album.artist.id === null ? undefined : artistPath(album.artist.id, query)}
            />
          )}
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
