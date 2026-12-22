import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { BearMark } from '../../shared/BearMark'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { getRows, type HomeRows, refresh } from './api'
import { EditRowsPanel } from './EditRowsPanel'
import { PlaylistCard } from './PlaylistCard'

// How often the home asks again while a check of ListenBrainz runs.
const CHECKING_POLL_MS = 1500

/** Discovery's home: one row of Playlist cards per series ("Shelves"). */
export default function DiscoveryPage() {
  const [home, setHome] = useState<HomeRows | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [refreshError, setRefreshError] = useState<string | null>(null)
  const [editingRows, setEditingRows] = useState(false)

  const load = useCallback(async () => {
    try {
      setHome(await getRows())
      setLoadError(null)
    } catch (err) {
      setLoadError(errorDetail(err))
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const checking = home?.checking ?? false
  useEffect(() => {
    if (!checking) return
    const timer = window.setTimeout(() => void load(), CHECKING_POLL_MS)
    return () => window.clearTimeout(timer)
  }, [checking, home, load])

  async function handleRefresh() {
    setRefreshError(null)
    try {
      await refresh()
    } catch (err) {
      setRefreshError(errorDetail(err))
    }
    await load()
  }

  if (home !== null && home.username === '') {
    return (
      <section>
        <h1 className="mb-6 text-2xl font-bold text-fg">Discovery</h1>
        <EmptyState />
      </section>
    )
  }

  return (
    <section>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-fg">Discovery</h1>
        <div className="flex items-center gap-2">
          {checking && (
            <span role="status" className="text-xs text-muted">
              Checking ListenBrainz…
            </span>
          )}
          <button type="button" className={BUTTON_SECONDARY} disabled={checking || home === null} onClick={() => void handleRefresh()}>
            Refresh
          </button>
          <button
            type="button"
            className={BUTTON_SECONDARY}
            aria-expanded={editingRows}
            disabled={home === null}
            onClick={() => setEditingRows((open) => !open)}
          >
            Edit rows
          </button>
        </div>
      </div>

      {editingRows && home !== null && (
        <EditRowsPanel layout={home.layout} onSaved={setHome} onDone={() => setEditingRows(false)} />
      )}

      {(home?.notice || refreshError || loadError) && (
        <p role="alert" className="mb-4 rounded border border-warning/50 bg-warning/10 px-3 py-2 text-sm break-words text-fg">
          {loadError !== null
            ? `Couldn't load your playlists: ${loadError}`
            : refreshError !== null
              ? `Couldn't start a check: ${refreshError}`
              : home?.notice}
        </p>
      )}

      {home === null ? (
        loadError === null && <p className="text-muted">Loading playlists…</p>
      ) : (
        <div className="flex flex-col gap-8">
          {home.rows.map((row) => (
            <section key={row.series} aria-labelledby={`series-${row.series}`}>
              <div className="mb-2 flex items-baseline justify-between gap-3">
                <div className="min-w-0">
                  <h2 id={`series-${row.series}`} className="text-lg font-semibold">
                    {row.name}
                  </h2>
                  <p className="text-xs text-muted">{row.blurb}</p>
                </div>
              </div>
              {row.playlists.length === 0 ? (
                <p className="text-sm text-muted">No playlists yet.</p>
              ) : (
                <ul className="-mx-1 flex gap-3 overflow-x-auto px-1 pb-2">
                  {row.playlists.map((playlist) => (
                    <PlaylistCard key={playlist.id} playlist={playlist} series={row} />
                  ))}
                </ul>
              )}
            </section>
          ))}
        </div>
      )}
    </section>
  )
}

/** No ListenBrainz username yet: where to set one, and how plays reach ListenBrainz. */
function EmptyState() {
  return (
    <div className="mx-auto mt-16 max-w-md rounded border border-line bg-raised p-6 text-center">
      <BearMark className="mx-auto mb-3 size-12" />
      <p className="font-semibold">Add your ListenBrainz username to see your playlists</p>
      <p className="mt-1 text-sm text-muted">
        ListenBrainz makes them from what you play. Turn on ListenBrainz scrobbling in Navidrome so your plays reach it.
      </p>
      <Link to="/settings" className={`${BUTTON_PRIMARY} mt-4 inline-block`}>
        Open Settings
      </Link>
    </div>
  )
}
