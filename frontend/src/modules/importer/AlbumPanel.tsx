import { useCallback, useEffect, useState } from 'react'
import { chooseAlbumRelease, getIncomingAlbum, type AlbumCandidate, type IncomingAlbumDetail } from './api'
import { AlbumBand } from './AlbumBand'
import { AlbumTracklist } from './AlbumTracklist'
import { ReleaseColumn } from './ReleaseColumn'

type Props = {
  albumId: string
  /** Changes whenever a member changes (finishes matching, joins, leaves): the panel reloads. */
  membersKey: string
}

/**
 * The album panel of an Incoming album: the band, then two columns, Release (its album
 * Candidates and a search box) and Tracks (the chosen Release's tracklist with each file on its
 * track). Read-only for now: placing by hand and Accept album come with album-review 03.
 */
export function AlbumPanel({ albumId, membersKey }: Props) {
  const [album, setAlbum] = useState<IncomingAlbumDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [choosing, setChoosing] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      setAlbum(await getIncomingAlbum(albumId))
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }, [albumId])

  useEffect(() => {
    void load()
  }, [load, membersKey])

  async function choose(candidate: AlbumCandidate) {
    setChoosing(candidate.id)
    try {
      setAlbum(await chooseAlbumRelease(albumId, candidate))
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setChoosing(null)
    }
  }

  if (album === null) {
    return (
      <div className="min-w-0 rounded border border-line p-3">
        {error ? <p className="text-sm text-danger">{error}</p> : <p className="text-sm text-muted">Loading…</p>}
      </div>
    )
  }
  const chosen = album.candidates.find((c) => c.id === album.chosen_id) ?? null
  return (
    // No overflow-hidden here: it would stop the band from sticking.
    <div data-album-panel={album.id} className="@container min-w-0 rounded border border-line">
      <AlbumBand album={album} chosen={chosen} />
      <div className="grid grid-cols-1 gap-4 p-3 @3xl:grid-cols-[2fr_3fr]">
        {error && <p className="text-sm text-danger @3xl:col-span-2">{error}</p>}
        <ReleaseColumn album={album} choosing={choosing} onChoose={choose} />
        <AlbumTracklist album={album} />
      </div>
    </div>
  )
}
