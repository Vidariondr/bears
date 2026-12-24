/** Where a Search's results live: the query is in the URL, so Back and reload show them again. */
export const SEARCH_PATH = '/discovery/search'

/** Where a Search album page lives: `/discovery/album/{deezerId}`, with the box's query as `?q=`. */
const ALBUM_PATH = /^\/discovery\/album\/(\d+)$/

/** The results URL for what the box holds (trimmed); null when there's nothing to search. */
export function searchPath(query: string): string | null {
  const q = query.trim()
  if (q === '') return null
  return `${SEARCH_PATH}?${new URLSearchParams({ q }).toString()}`
}

/** A Deezer album's page, carrying the query the box holds so the box keeps showing it. */
export function albumPath(deezerId: number, query: string): string {
  const q = query.trim()
  const path = `/discovery/album/${deezerId}`
  return q === '' ? path : `${path}?${new URLSearchParams({ q }).toString()}`
}

/** The query a URL searches for (trimmed): a Search's results, or the query an album page was
 * opened from; '' anywhere else. */
export function searchQuery(pathname: string, search: string): string {
  if (pathname !== SEARCH_PATH && searchAlbumId(pathname) === null) return ''
  return (new URLSearchParams(search).get('q') ?? '').trim()
}

/** The Deezer album id of an album page's URL; null when it isn't one. */
export function searchAlbumId(pathname: string): number | null {
  const match = ALBUM_PATH.exec(pathname)
  return match === null ? null : Number(match[1])
}
