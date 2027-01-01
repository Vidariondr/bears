import { useEffect, useState } from 'react'
import { ApiError } from '../../shared/api'
import { AlbumComment } from '../../shared/AlbumComment'
import { CoverArt } from '../../shared/CoverArt'
import { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import {
  albumCoverUrl,
  listAlbums,
  moveToAlbum,
  previewMoveToAlbum,
  type AlbumMovePreview,
  type LibraryAlbum,
  type TrackDetail,
} from './api'

const SEARCH_DELAY_MS = 250
const SHOWN = 20

type Props = {
  track: TrackDetail
  /** The move went through. */
  onMoved: () => void
  /** Back to the track's tags. */
  onBack: () => void
}

/**
 * "Move to album": search the Library's albums, pick one, see what the move does (Navidrome's
 * verdict, where the file goes, a track number already taken there), then move. The track
 * takes the album's album-level tags; the backend works out the rest.
 */
export function MoveToAlbum({ track, onMoved, onBack }: Props) {
  const [query, setQuery] = useState(track.tags.album_artist ?? track.tags.artist ?? '')
  const [albums, setAlbums] = useState<LibraryAlbum[] | null>(null)
  const [picked, setPicked] = useState<LibraryAlbum | null>(null)
  const [preview, setPreview] = useState<AlbumMovePreview | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    const timer = setTimeout(() => {
      listAlbums({ q: query, artist: null, filters: [] })
        .then((page) => {
          if (live) setAlbums(page.albums.slice(0, SHOWN))
        })
        .catch((err) => {
          if (live) setError(errorDetail(err))
        })
    }, SEARCH_DELAY_MS)
    return () => {
      live = false
      clearTimeout(timer)
    }
  }, [query])

  async function pick(album: LibraryAlbum) {
    setPicked(album)
    setPreview(null)
    setError(null)
    setBusy(true)
    try {
      setPreview(await previewMoveToAlbum(track.id, album.id))
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setBusy(false)
    }
  }

  async function move() {
    if (!picked || !preview) return
    setBusy(true)
    setError(null)
    try {
      await moveToAlbum(track.id, picked.id, preview.confirm)
      onMoved()
    } catch (err) {
      if (err instanceof ApiError && err.code === 'confirmation_needed') {
        // Something changed since the preview: show the current one and ask again.
        setPreview(await previewMoveToAlbum(track.id, picked.id).catch(() => null))
      } else {
        setError(errorDetail(err))
      }
    } finally {
      setBusy(false)
    }
  }

  if (picked) {
    const blocked = preview?.blocked ?? []
    return (
      <section aria-label="Move to album" className="space-y-2 text-sm">
        <AlbumLine album={picked} />
        {!preview && !error && <p className="text-muted">Checking…</p>}
        {preview && (
          <div role="alert" className="space-y-1">
            {preview.moves_to ? (
              <p className="break-all text-muted">
                Will move to <code>{preview.moves_to}</code>
                {preview.move_waits && ' once Navidrome has rescanned'}.
              </p>
            ) : (
              <p className="text-muted">The file stays where it is.</p>
            )}
            {preview.warnings.map((m) => (
              <p key={m} className="text-warning">
                {m}
              </p>
            ))}
            {preview.messages.map((m) => (
              <p key={m} className={preview.verdict === 'unchanged' ? 'text-muted' : 'text-warning'}>
                {m}
              </p>
            ))}
            {blocked.map((m) => (
              <p key={m} className="text-danger">
                {m}
              </p>
            ))}
          </div>
        )}
        {error && <p className="text-danger">{error}</p>}
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" disabled={busy} onClick={() => setPicked(null)} className={BUTTON_SECONDARY}>
            Pick another album
          </button>
          <button
            type="button"
            disabled={busy || !preview || blocked.length > 0}
            onClick={() => void move()}
            className={BUTTON_PRIMARY}
          >
            {busy && preview ? 'Moving…' : preview && preview.verdict !== 'unchanged' ? 'Move anyway' : 'Move'}
          </button>
        </div>
      </section>
    )
  }

  return (
    <section aria-label="Move to album" className="space-y-2 text-sm">
      <label className="block text-xs text-muted">
        Move to album
        <input
          type="search"
          value={query}
          autoFocus
          placeholder="Album or artist"
          onChange={(e) => setQuery(e.target.value)}
          className={`${INPUT} mt-0.5 w-full px-2 py-1`}
        />
      </label>
      {error && <p className="text-danger">{error}</p>}
      {albums == null ? (
        <p className="text-muted">Searching…</p>
      ) : albums.length === 0 ? (
        <p className="text-muted">No album matches.</p>
      ) : (
        <ul className="max-h-72 divide-y divide-line overflow-y-auto rounded border border-line">
          {albums.map((album) => (
            <li key={album.id}>
              <button type="button" onClick={() => void pick(album)} className="w-full p-1.5 text-left hover:bg-fg/5">
                <AlbumLine album={album} />
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex justify-end">
        <button type="button" onClick={onBack} className={BUTTON_SECONDARY}>
          Back
        </button>
      </div>
    </section>
  )
}

function AlbumLine({ album }: { album: LibraryAlbum }) {
  return (
    <span className="flex min-w-0 items-center gap-2">
      <CoverArt url={albumCoverUrl(album.id)} size="sm" />
      <span className="min-w-0">
        <span className="block truncate font-medium">
          {album.album ?? 'Unknown album'}
          <AlbumComment comment={album.album_comment} />
        </span>
        <span className="block truncate text-xs text-muted">
          {album.album_artist ?? 'Unknown artist'}
          {album.year != null && ` · ${album.year}`}
        </span>
      </span>
    </span>
  )
}
