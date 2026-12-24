import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { BUTTON_SECONDARY } from '../../shared/controls'
import { searchPath } from './searchUrl'

/**
 * What a Search page (results, album, artist) loads from Deezer: `load(key)` once per `key`,
 * again on `tryAgain`. `page` is null until it arrives; `failed` when it couldn't. `load` must be
 * stable (a module function such as `getSearchAlbum`).
 */
export function useDeezerPage<K, T>(key: K, load: (key: K) => Promise<T>) {
  const [page, setPage] = useState<T | null>(null)
  const [failed, setFailed] = useState(false)
  // Bumped by "Try again" to ask Deezer once more.
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let current = true
    load(key)
      .then((found) => current && setPage(found))
      .catch(() => current && setFailed(true))
    return () => {
      current = false
    }
  }, [key, load, attempt])

  function tryAgain() {
    setFailed(false)
    setAttempt((n) => n + 1)
  }

  return { page, setPage, failed, tryAgain }
}

/** A Search page's "Couldn't reach Deezer." with Try again. */
export function DeezerUnreachable({ onTryAgain }: { onTryAgain: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded border border-warning/50 bg-warning/10 p-3 text-sm">
      Couldn't reach Deezer.
      <button type="button" className={BUTTON_SECONDARY} onClick={onTryAgain}>
        Try again
      </button>
    </div>
  )
}

/** "← Back" on a Search album or artist page: a step back in history (to the page it was opened
 * from); a page opened straight from a link goes to the results of its query instead, or the
 * Discovery home. */
export function BackButton({ query }: { query: string }) {
  const navigate = useNavigate()
  const location = useLocation()
  const fallback = searchPath(query) ?? '/discovery'
  if (location.key === 'default') {
    return (
      <Link to={fallback} className="mb-3 inline-block text-sm text-muted hover:text-fg">
        ← Back
      </Link>
    )
  }
  return (
    <button type="button" className="mb-3 text-sm text-muted hover:text-fg" onClick={() => void navigate(-1)}>
      ← Back
    </button>
  )
}
