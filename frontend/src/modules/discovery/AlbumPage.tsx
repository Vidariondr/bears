import { Link } from 'react-router'
import { CoverArt } from '../../shared/CoverArt'
import { FloatingPlayer } from '../../shared/FloatingPlayer'
import { downloadSearchTracks, getSearchAlbum } from './api'
import { inLibraryOf } from './labels'
import { withRequests } from './picks'
import { BackButton, DeezerUnreachable, useDeezerPage } from './SearchPage'
import { searchRow } from './searchRow'
import { artistPath } from './searchUrl'
import { DownloadBar, PickTools, TrackTable, useTrackPicks, useTrackPreview } from './TrackRows'

/** A Search album page (`/discovery/album/{deezerId}?q=…`), under the box: "← Back", the header,
 * "Tick all not in Library" and the tracklist as numbered rows. Downloads name this album. Give
 * it a key that changes with the album. */
export function AlbumPage({ albumId, query }: { albumId: number; query: string }) {
  const { page: album, setPage: setAlbum, failed, tryAgain } = useDeezerPage(albumId, getSearchAlbum)
  const preview = useTrackPreview()
  const rows = album === null ? [] : album.tracks.map((track, index) => ({ ...searchRow(track, query), number: index + 1 }))
  const picks = useTrackPicks(album === null ? null : `album-${albumId}`, rows, async (keys) => {
    const requested = await downloadSearchTracks(keys.map(Number), album?.title)
    setAlbum((shown) => shown && { ...shown, tracks: withRequests(shown.tracks, requested) })
  })
  const canPick = album?.downloads_available ?? false

  return (
    <div className={preview.player ? 'pb-36 md:pb-28' : ''}>
      <BackButton query={query} />
      {failed ? (
        <DeezerUnreachable onTryAgain={tryAgain} />
      ) : album === null ? (
        <p className="text-sm text-muted">Loading the album…</p>
      ) : (
        <>
          <header className="mb-6 flex flex-wrap items-end gap-5">
            <CoverArt url={album.cover} size="xl" />
            <div className="min-w-0">
              {album.record_type && (
                <p className="text-xs font-semibold tracking-wide text-muted uppercase">{album.record_type}</p>
              )}
              <h2 className="text-2xl font-bold break-words text-fg">{album.title}</h2>
              <p className="mt-1 text-sm">
                {album.artist.id === null ? (
                  <span className="font-semibold">{album.artist.name}</span>
                ) : (
                  <Link to={artistPath(album.artist.id, query)} className="font-semibold hover:underline">
                    {album.artist.name}
                  </Link>
                )}
                <span className="text-muted">
                  {album.year !== null && ` · ${album.year}`} · {inLibraryOf(album.tracks)}
                </span>
              </p>
            </div>
          </header>
          {canPick && rows.length > 0 && <PickTools rows={rows} picks={picks} />}
          <TrackTable
            rows={rows}
            preview={preview}
            picks={canPick ? picks : null}
            columns={{ cover: false, album: false, number: true }}
            empty="This album has no tracks."
          />
          {canPick && picks.picked.size > 0 && <DownloadBar picks={picks} />}
        </>
      )}
      {preview.player && <FloatingPlayer track={preview.player} onClose={preview.close} />}
    </div>
  )
}
