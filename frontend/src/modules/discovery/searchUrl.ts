/** Where a Search's results live: the query is in the URL, so Back and reload show them again. */
export const SEARCH_PATH = '/discovery/search'

/** The results URL for what the box holds (trimmed); null when there's nothing to search. */
export function searchPath(query: string): string | null {
  const q = query.trim()
  if (q === '') return null
  return `${SEARCH_PATH}?${new URLSearchParams({ q }).toString()}`
}

/** The query a URL searches for (trimmed); '' when it isn't a Search's results. */
export function searchQuery(pathname: string, search: string): string {
  if (pathname !== SEARCH_PATH) return ''
  return (new URLSearchParams(search).get('q') ?? '').trim()
}
