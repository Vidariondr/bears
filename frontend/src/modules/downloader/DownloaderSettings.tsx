import { useEffect, useState } from 'react'
import { errorDetail } from '../../shared/errorDetail'
import {
  getConnection,
  getDownloaderSettings,
  saveDownloaderSettings,
  type Connection,
  type Source,
} from './api'
import { SOURCE_ORDERS, sourceOrderValue } from './sourceOrder'

/** The Settings page's Downloader section: whether slskd is reachable and logged in to
 * Soulseek, and the order of the Download sources. Loads on its own, so a slow or failing check
 * never holds up the other settings; the order is saved as soon as it's chosen. */
export default function DownloaderSettings() {
  const [connection, setConnection] = useState<Connection | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    getConnection()
      .then((data) => {
        if (!cancelled) setConnection(data)
      })
      .catch((err) => {
        if (!cancelled) setError(errorDetail(err))
      })
    return () => {
      cancelled = true
    }
  }, [])

  const connected = connection?.slskd === 'connected'
  const text =
    error !== null
      ? `Couldn't check the Soulseek connection: ${error}`
      : connection === null
        ? 'Checking…'
        : connection.message
  const tone =
    connection === null && error === null ? 'text-muted' : connected ? 'text-success' : 'text-warning'

  return (
    <section aria-labelledby="downloader-settings">
      <h2 id="downloader-settings" className="border-y border-line px-4 py-2 text-sm font-semibold">
        Downloader
      </h2>
      <div className="grid gap-x-6 gap-y-2 px-4 py-4 md:grid-cols-[13rem_minmax(0,1fr)]">
        <div className="space-y-1">
          <p className="block text-sm font-semibold">Soulseek</p>
          <p className="text-xs text-muted">
            Downloads from Soulseek go through slskd, running next to Bears.
          </p>
        </div>
        <p role="status" className={`min-w-0 break-words text-sm ${tone}`}>
          {text}
        </p>
      </div>
      <SourceOrder />
    </section>
  )
}

function SourceOrder() {
  const [order, setOrder] = useState<Source[] | null>(null)
  const [state, setState] = useState<{ error: string | null; saved: boolean }>({ error: null, saved: false })

  useEffect(() => {
    let cancelled = false
    getDownloaderSettings()
      .then((data) => {
        if (!cancelled) setOrder(data.source_order)
      })
      .catch((err) => {
        if (!cancelled) setState({ error: `Couldn't load the order: ${errorDetail(err)}`, saved: false })
      })
    return () => {
      cancelled = true
    }
  }, [])

  async function choose(value: string) {
    const chosen = SOURCE_ORDERS.find((o) => sourceOrderValue(o.order) === value)
    if (!chosen) return
    const before = order
    setOrder(chosen.order)
    try {
      setOrder((await saveDownloaderSettings({ source_order: chosen.order })).source_order)
      setState({ error: null, saved: true })
    } catch (err) {
      setOrder(before)
      setState({ error: `Couldn't save the order: ${errorDetail(err)}`, saved: false })
    }
  }

  return (
    <div className="grid border-t border-line gap-x-6 gap-y-2 px-4 py-4 md:grid-cols-[13rem_minmax(0,1fr)]">
      <div className="space-y-1">
        <label className="block text-sm font-semibold" htmlFor="source-order">
          Where to look
        </label>
        <p className="text-xs text-muted">
          A download tries the next place only when the one before finds nothing. On YouTube you
          pick the video yourself. Saved as soon as you choose.
        </p>
      </div>
      <div className="min-w-0 space-y-1">
        <select
          id="source-order"
          className="w-full rounded border border-line bg-surface px-2 py-1.5 text-sm text-fg md:w-auto"
          value={order ? sourceOrderValue(order) : ''}
          disabled={order === null}
          onChange={(e) => void choose(e.target.value)}
        >
          {order === null && <option value="">Loading…</option>}
          {SOURCE_ORDERS.map((o) => (
            <option key={o.label} value={sourceOrderValue(o.order)}>
              {o.label}
            </option>
          ))}
        </select>
        {state.error !== null && (
          <p role="alert" className="text-xs text-danger">
            {state.error}
          </p>
        )}
        {state.saved && (
          <p role="status" className="text-xs text-success">
            Saved
          </p>
        )}
      </div>
    </div>
  )
}
