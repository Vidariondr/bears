import { useEffect, useState } from 'react'
import { BUTTON_PRIMARY, INPUT } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import {
  getConnection,
  getDownloaderSettings,
  saveDownloaderSettings,
  type Connection,
  type DownloaderSettings as Settings,
  type Source,
} from './api'
import { SOURCE_ORDERS, sourceOrderValue } from './sourceOrder'

type Numbers = Omit<Settings, 'source_order'>

/** The Settings page's Downloader section: whether slskd is reachable and logged in to
 * Soulseek, and the downloader's own settings (the source order and its numbers, saved with
 * their own button). Loads on its own, so a slow or failing check never holds up the other
 * settings. */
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
      <NumberSettings />
    </section>
  )
}

const FIELDS: { key: keyof Numbers; label: string; hint: string; min: number; max: number; unit: string }[] = [
  {
    key: 'downloads_at_once',
    label: 'Downloads at once',
    hint: 'How many tracks download side by side; the rest wait their turn.',
    min: 1,
    max: 10,
    unit: '',
  },
  {
    key: 'stuck_timeout_minutes',
    label: 'Give up on a stuck download after',
    hint: 'When no data arrives for this long, Bears tries the next file.',
    min: 1,
    max: 120,
    unit: 'minutes',
  },
]

function NumberSettings() {
  const [values, setValues] = useState<Record<keyof Numbers, string> | null>(null)
  const [order, setOrder] = useState<Source[]>(['soulseek', 'youtube'])
  const [loadError, setLoadError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    getDownloaderSettings()
      .then((data) => {
        if (cancelled) return
        setValues(asText(data))
        setOrder(data.source_order)
      })
      .catch((err) => {
        if (!cancelled) setLoadError(errorDetail(err))
      })
    return () => {
      cancelled = true
    }
  }, [])

  if (loadError !== null) {
    return (
      <p role="alert" className="px-4 pb-4 text-sm text-danger">
        Couldn't load the downloader settings: {loadError}
      </p>
    )
  }
  if (values === null) return <p className="px-4 pb-4 text-sm text-muted">Loading…</p>

  async function save() {
    if (values === null) return
    setSaving(true)
    setSaved(false)
    setSaveError(null)
    try {
      const stored = await saveDownloaderSettings({
        downloads_at_once: Number(values.downloads_at_once),
        stuck_timeout_minutes: Number(values.stuck_timeout_minutes),
        source_order: order,
      })
      setValues(asText(stored))
      setOrder(stored.source_order)
      setSaved(true)
    } catch (err) {
      setSaveError(errorDetail(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="space-y-4 px-4 pb-4">
      <div className="grid gap-x-6 gap-y-2 md:grid-cols-[13rem_minmax(0,1fr)]">
        <div className="space-y-1">
          <label className="block text-sm font-semibold" htmlFor="downloader-source-order">
            Where to look
          </label>
          <p className="text-xs text-muted">
            A download tries the next place only when the one before finds nothing. On YouTube you
            pick the video yourself.
          </p>
        </div>
        <div className="min-w-0">
          <select
            id="downloader-source-order"
            className={`${INPUT} max-w-full`}
            value={sourceOrderValue(order)}
            onChange={(e) => {
              const chosen = SOURCE_ORDERS.find((o) => sourceOrderValue(o.order) === e.target.value)
              if (!chosen) return
              setSaved(false)
              setOrder(chosen.order)
            }}
          >
            {SOURCE_ORDERS.map((o) => (
              <option key={o.label} value={sourceOrderValue(o.order)}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
      </div>
      {FIELDS.map((field) => (
        <div key={field.key} className="grid gap-x-6 gap-y-2 md:grid-cols-[13rem_minmax(0,1fr)]">
          <div className="space-y-1">
            <label className="block text-sm font-semibold" htmlFor={`downloader-${field.key}`}>
              {field.label}
            </label>
            <p className="text-xs text-muted">{field.hint}</p>
          </div>
          <div className="flex items-center gap-2 text-sm">
            <input
              id={`downloader-${field.key}`}
              type="number"
              inputMode="numeric"
              min={field.min}
              max={field.max}
              step={1}
              className={`${INPUT} w-20`}
              value={values[field.key]}
              onChange={(e) => {
                setSaved(false)
                setValues({ ...values, [field.key]: e.target.value })
              }}
            />
            {field.unit && <span className="text-muted">{field.unit}</span>}
          </div>
        </div>
      ))}
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className={BUTTON_PRIMARY} disabled={saving} onClick={() => void save()}>
          {saving ? 'Saving…' : 'Save downloader settings'}
        </button>
        {saved && (
          <span role="status" className="text-sm text-success">
            Saved
          </span>
        )}
        {saveError !== null && (
          <span role="alert" className="min-w-0 break-words text-sm text-danger">
            {saveError}
          </span>
        )}
      </div>
    </div>
  )
}

function asText(numbers: Numbers): Record<keyof Numbers, string> {
  return {
    downloads_at_once: String(numbers.downloads_at_once),
    stuck_timeout_minutes: String(numbers.stuck_timeout_minutes),
  }
}
