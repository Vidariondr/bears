import { type Ref, useEffect, useImperativeHandle, useState } from 'react'
import { errorDetail } from '../../shared/errorDetail'
import {
  getConnection,
  getQualitySettings,
  saveQualitySettings,
  type Connection,
  type QualitySettings,
} from './api'
import { qualityRangeProblem } from './qualityRange'

/** What the Settings page's Save calls: stores this section's settings (throws when they can't
 * be saved, with a message to show). */
export type DownloaderSettingsHandle = { save: () => Promise<void> }

const SELECT =
  'w-full rounded border border-line bg-surface px-2 py-1.5 text-sm text-fg sm:w-auto'

/** The Settings page's Downloader section: whether slskd is reachable and logged in to
 * Soulseek, and the quality range for Soulseek files. Loads on its own, so a slow or failing
 * check never holds up the other settings; the page's Save saves it through `ref`. */
export default function DownloaderSettings({ ref }: { ref?: Ref<DownloaderSettingsHandle> }) {
  const [connection, setConnection] = useState<Connection | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [quality, setQuality] = useState<QualitySettings | null>(null)
  const [qualityError, setQualityError] = useState<string | null>(null)
  const [floor, setFloor] = useState('')
  const [ceiling, setCeiling] = useState('')

  useEffect(() => {
    let cancelled = false
    getConnection()
      .then((data) => {
        if (!cancelled) setConnection(data)
      })
      .catch((err) => {
        if (!cancelled) setError(errorDetail(err))
      })
    getQualitySettings()
      .then((data) => {
        if (cancelled) return
        setQuality(data)
        setFloor(data.quality_floor)
        setCeiling(data.quality_ceiling)
      })
      .catch((err) => {
        if (!cancelled) setQualityError(errorDetail(err))
      })
    return () => {
      cancelled = true
    }
  }, [])

  const problem = quality === null ? null : qualityRangeProblem(quality.quality_scale, floor, ceiling)

  useImperativeHandle(
    ref,
    () => ({
      async save() {
        if (quality === null) return // never loaded: nothing to save
        if (floor === quality.quality_floor && ceiling === quality.quality_ceiling) return
        if (problem !== null) throw new Error(problem)
        setQuality(await saveQualitySettings(floor, ceiling))
      },
    }),
    [quality, floor, ceiling, problem],
  )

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

      <div className="grid gap-x-6 gap-y-2 border-t border-line px-4 py-4 md:grid-cols-[13rem_minmax(0,1fr)]">
        <div className="space-y-1">
          <p className="block text-sm font-semibold">Soulseek quality</p>
          <p className="text-xs text-muted">
            Files outside this range are skipped. Among the rest, the best quality is picked.
          </p>
        </div>
        <div className="min-w-0 space-y-2">
          {qualityError !== null ? (
            <p role="alert" className="break-words text-sm text-danger">
              Couldn't load the quality range: {qualityError}
            </p>
          ) : quality === null ? (
            <p className="text-sm text-muted">Loading…</p>
          ) : (
            <>
              <label className="flex flex-col gap-1 text-sm sm:flex-row sm:items-center sm:gap-2">
                <span className="sm:w-20">Best</span>
                <select
                  id="quality-ceiling"
                  className={SELECT}
                  value={ceiling}
                  onChange={(e) => setCeiling(e.target.value)}
                >
                  {quality.quality_scale.map((choice) => (
                    <option key={choice.id} value={choice.id}>
                      {choice.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1 text-sm sm:flex-row sm:items-center sm:gap-2">
                <span className="sm:w-20">Lowest</span>
                <select
                  id="quality-floor"
                  className={SELECT}
                  value={floor}
                  onChange={(e) => setFloor(e.target.value)}
                >
                  {quality.quality_scale.map((choice) => (
                    <option key={choice.id} value={choice.id}>
                      {choice.label}
                    </option>
                  ))}
                </select>
              </label>
              {problem !== null && (
                <p role="alert" className="break-words text-xs text-danger">
                  {problem}
                </p>
              )}
            </>
          )}
        </div>
      </div>
    </section>
  )
}
