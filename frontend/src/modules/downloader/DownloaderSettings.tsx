import { useEffect, useState } from 'react'
import { errorDetail } from '../../shared/errorDetail'
import { getConnection, type Connection } from './api'

/** The Settings page's Downloader section: whether slskd is reachable and logged in to
 * Soulseek. Loads on its own, so a slow or failing check never holds up the other settings. */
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
    </section>
  )
}
