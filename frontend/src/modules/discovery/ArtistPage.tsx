import { useEffect, useState } from 'react'
import { BUTTON_SECONDARY } from '../../shared/controls'
import { FloatingPlayer } from '../../shared/FloatingPlayer'
import { downloadSearchTracks, getSearchArtist, type SearchArtistPage } from './api'
import { BackButton } from './AlbumPage'
import { discographyGroups } from './discography'
import { withRequests } from './picks'
import { AlbumCard, ArtistPicture, InLibraryMark } from './SearchCards'
import { searchRow } from './searchRow'
import { DownloadBar, TrackTable, useTrackPicks, useTrackPreview } from './TrackRows'

/** A Search artist page (`/discovery/artist/{deezerId}?q=…`), under the box: "← Back", the
 * header, Top songs (Deezer's top 10, tickable; a download names each track's own album), then
 * Albums, EPs and Singles as cards opening the album page. Give it a key that changes with the
 * artist. */
export function ArtistPage({ artistId, query }: { artistId: number; query: string }) {
  const [artist, setArtist] = useState<SearchArtistPage | null>(null)
  const [failed, setFailed] = useState(false)
  // Bumped by "Try again" to ask Deezer once more.
  const [attempt, setAttempt] = useState(0)
  const preview = useTrackPreview()
  const rows = artist === null ? [] : artist.top.map((track) => searchRow(track, query))
  const picks = useTrackPicks(artist === null ? null : `artist-${artistId}`, rows, async (keys) => {
    const requested = await downloadSearchTracks(keys.map(Number))
    setArtist((shown) => shown && { ...shown, top: withRequests(shown.top, requested) })
  })
  const canPick = artist?.downloads_available ?? false

  useEffect(() => {
    let current = true
    getSearchArtist(artistId)
      .then((found) => current && setArtist(found))
      .catch(() => current && setFailed(true))
    return () => {
      current = false
    }
  }, [artistId, attempt])

  function tryAgain() {
    setFailed(false)
    setAttempt((n) => n + 1)
  }

  return (
    <div className={preview.player ? 'pb-36 md:pb-28' : ''}>
      <BackButton query={query} />
      {failed ? (
        <div role="alert" className="flex flex-wrap items-center gap-3 rounded border border-warning/50 bg-warning/10 p-3 text-sm">
          Couldn't reach Deezer.
          <button type="button" className={BUTTON_SECONDARY} onClick={tryAgain}>
            Try again
          </button>
        </div>
      ) : artist === null ? (
        <p className="text-sm text-muted">Loading the artist…</p>
      ) : (
        <>
          <header className="mb-6 flex flex-wrap items-end gap-5">
            <ArtistPicture url={artist.picture} size="header" />
            <div className="min-w-0">
              <p className="text-xs font-semibold tracking-wide text-muted uppercase">Artist</p>
              <h2 className="text-3xl font-bold break-words text-fg">{artist.name}</h2>
              <p className="mt-1 flex items-center gap-2 text-sm text-muted">
                {artist.releases.length === 1 ? '1 release' : `${artist.releases.length} releases`}
                {artist.in_library && <InLibraryMark />}
              </p>
            </div>
          </header>
          {rows.length > 0 && (
            <section aria-labelledby="artist-top" className="mb-6">
              <h3 id="artist-top" className="mb-1 text-lg font-semibold">
                Top songs
              </h3>
              <TrackTable
                rows={rows}
                preview={preview}
                picks={canPick ? picks : null}
                columns={{ artist: false }}
                empty="No top songs."
              />
            </section>
          )}
          {discographyGroups(artist.releases).map((group) => (
            <section key={group.recordType} aria-labelledby={`artist-${group.recordType}`} className="mb-6">
              <h3 id={`artist-${group.recordType}`} className="mb-1 text-lg font-semibold">
                {group.title}
              </h3>
              <ul className="-mx-1 flex flex-wrap gap-3 px-1">
                {group.releases.map((release) => (
                  <AlbumCard
                    key={release.deezer_id}
                    album={release}
                    query={query}
                    sub={release.year === null ? '' : String(release.year)}
                  />
                ))}
              </ul>
            </section>
          ))}
          {/* After the discography, so it stays at the bottom while the page scrolls. */}
          {canPick && picks.picked.size > 0 && <DownloadBar picks={picks} />}
        </>
      )}
      {preview.player && <FloatingPlayer track={preview.player} onClose={preview.close} />}
    </div>
  )
}
