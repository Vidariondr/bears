import { useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { CoverArt } from '../../shared/CoverArt'
import type { SearchAlbum, SearchArtist } from './api'
import { albumPath, artistPath } from './searchUrl'

// How many cards a results group shows, in one scrolling row, before "Show more".
const CARDS_SHOWN = 6

/** The "In Library" mark under a card's name. */
export function InLibraryMark() {
  return (
    <span className="rounded border border-line px-1.5 py-0.5 text-[0.6875rem] whitespace-nowrap text-muted">In Library</span>
  )
}

/** A results group of cards (Artists, Albums): one horizontally scrolling row of the first few;
 * "Show more" turns it into a wrapping grid of all of them. `id` labels the section. */
export function CardGroup<T>({
  id,
  title,
  items,
  card,
}: {
  id: string
  title: string
  items: T[]
  card: (item: T) => ReactNode
}) {
  const [more, setMore] = useState(false)
  return (
    <section aria-labelledby={id} className="mb-6">
      <div className="mb-1 flex items-baseline justify-between">
        <h2 id={id} className="text-lg font-semibold">
          {title}
        </h2>
        {items.length > CARDS_SHOWN && (
          <button type="button" className="text-xs text-muted hover:text-fg" onClick={() => setMore((open) => !open)}>
            {more ? 'Show less' : 'Show more'}
          </button>
        )}
      </div>
      <ul className={`-mx-1 flex gap-3 px-1 pb-2 ${more ? 'flex-wrap' : 'overflow-x-auto'}`}>
        {(more ? items : items.slice(0, CARDS_SHOWN)).map(card)}
      </ul>
    </section>
  )
}

/** An album's cover card: the cover and title open its album page (carrying `query` for the box).
 * Under the title: `sub` (the artist in results, the year on an artist page), a link to
 * `subHref` when given (the artist page), and the In Library mark. */
export function AlbumCard({ album, query, sub, subHref }: { album: SearchAlbum; query: string; sub: string; subHref?: string }) {
  return (
    <li className="flex w-40 shrink-0 flex-col gap-1 rounded p-1 hover:bg-fg/5">
      <Link to={albumPath(album.deezer_id, query)} className="flex w-full flex-col gap-1 text-left">
        <CoverArt url={album.cover} size="card" />
        <span className="line-clamp-2 text-sm font-semibold">{album.title}</span>
      </Link>
      <span className="flex min-w-0 items-center gap-1.5 text-xs text-muted">
        {subHref === undefined ? (
          <span className="truncate">{sub}</span>
        ) : (
          <Link to={subHref} className="truncate hover:text-fg hover:underline">
            {sub}
          </Link>
        )}
        {album.in_library && <InLibraryMark />}
      </span>
    </li>
  )
}

/** An artist's round picture; a faint circle when Deezer has none or it won't load. `card`:
 * results (size-28); `header`: the artist page (size-32). */
export function ArtistPicture({ url, size }: { url: string | null; size: 'card' | 'header' }) {
  const [brokenUrl, setBrokenUrl] = useState<string | null>(null)
  const box = size === 'card' ? 'size-28' : 'size-32'
  if (!url || url === brokenUrl) {
    return <div role="img" aria-label="No picture" className={`${box} shrink-0 rounded-full bg-fg/5 ring-1 ring-line ring-inset`} />
  }
  return (
    <img src={url} alt="" onError={() => setBrokenUrl(url)} className={`${box} shrink-0 rounded-full object-cover ring-1 ring-line`} />
  )
}

/** An artist's round picture and name, opening the artist page (carrying `query` for the box). */
export function ArtistCard({ artist, query }: { artist: SearchArtist; query: string }) {
  return (
    <li className="w-32 shrink-0">
      <Link
        to={artistPath(artist.deezer_id, query)}
        className="flex w-full flex-col items-center gap-1 rounded p-1 text-center hover:bg-fg/5"
      >
        <ArtistPicture url={artist.picture} size="card" />
        <span className="line-clamp-2 text-sm font-semibold">{artist.name}</span>
        {artist.in_library && <InLibraryMark />}
      </Link>
    </li>
  )
}
