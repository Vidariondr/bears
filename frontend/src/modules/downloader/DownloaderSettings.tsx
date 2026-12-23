import { useEffect, useRef, useState } from 'react'
import { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import {
  getConnection,
  getDownloaderSettings,
  getQualitySettings,
  saveDownloaderSettings,
  removeYouTubeCookies,
  saveQualitySettings,
  uploadYouTubeCookies,
  type Connection,
  type DownloaderSettings as Settings,
  type QualitySettings,
  type Source,
} from './api'
import { qualityRangeProblem } from './qualityRange'
import { SOURCE_ORDERS, sourceOrderValue } from './sourceOrder'

type Numbers = Omit<Settings, 'source_order' | 'youtube_cookies'>

/** The Settings page's Downloader section: whether slskd is reachable and logged in to
 * Soulseek, and the downloader's own settings (the source order, its numbers and the Soulseek
 * quality range, saved with their own button). Loads on its own, so a slow or failing check never holds up the other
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
          <p className="text-xs text-muted" title="slskd">
            Downloads from Soulseek go through the Soulseek client running next to Bears.
          </p>
        </div>
        <p
          role="status"
          className={`min-w-0 break-words text-sm ${tone}`}
          title={connection?.detail ?? undefined}
        >
          {text}
        </p>
        {connection?.verification === false && (
          <>
            <p className="text-sm font-semibold">Checking downloads</p>
            <p
              className="min-w-0 break-words text-sm text-warning"
              title="Set ACOUSTID_API_KEY to have each file checked by what it sounds like."
            >
              Downloads aren’t checked: every Soulseek file goes to the importer as it is, even when it’s
              the wrong song.
            </p>
          </>
        )}
      </div>
      <NumberSettings />
      <YouTubeCookies />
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
  {
    key: 'youtube_option_count',
    label: 'YouTube options',
    hint: 'How many YouTube videos you pick from when a download reaches YouTube.',
    min: 1,
    max: 10,
    unit: 'videos',
  },
]

function NumberSettings() {
  const [values, setValues] = useState<Record<keyof Numbers, string> | null>(null)
  const [quality, setQuality] = useState<QualitySettings | null>(null)
  const [order, setOrder] = useState<Source[]>(['soulseek', 'youtube'])
  const [loadError, setLoadError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    Promise.all([getDownloaderSettings(), getQualitySettings()])
      .then(([data, range]) => {
        if (cancelled) return
        setValues(asText(data))
        setOrder(data.source_order)
        setQuality(range)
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
  if (values === null || quality === null) {
    return <p className="px-4 pb-4 text-sm text-muted">Loading…</p>
  }

  const rangeProblem = qualityRangeProblem(
    quality.quality_scale,
    quality.quality_floor,
    quality.quality_ceiling,
  )

  function setRange(change: Partial<QualitySettings>) {
    setSaved(false)
    setQuality((before) => (before === null ? before : { ...before, ...change }))
  }

  async function save() {
    if (values === null || quality === null) return
    setSaving(true)
    setSaved(false)
    setSaveError(null)
    try {
      const range = await saveQualitySettings(quality.quality_floor, quality.quality_ceiling)
      const stored = await saveDownloaderSettings({
        downloads_at_once: Number(values.downloads_at_once),
        stuck_timeout_minutes: Number(values.stuck_timeout_minutes),
        youtube_option_count: Number(values.youtube_option_count),
        source_order: order,
      })
      setQuality(range)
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
      <div className="grid gap-x-6 gap-y-2 md:grid-cols-[13rem_minmax(0,1fr)]">
        <div className="space-y-1">
          <p className="block text-sm font-semibold">Soulseek quality</p>
          <p className="text-xs text-muted">
            Files outside this range are skipped. Among the rest, the best quality is picked.
          </p>
        </div>
        <div className="min-w-0 space-y-2">
          {(
            [
              ['Best', 'quality_ceiling'],
              ['Lowest', 'quality_floor'],
            ] as const
          ).map(([label, key]) => (
            <label key={key} className="flex flex-col gap-1 text-sm sm:flex-row sm:items-center sm:gap-2">
              <span className="sm:w-16">{label}</span>
              <select
                id={`downloader-${key}`}
                className={`${INPUT} w-full sm:w-auto`}
                value={quality[key]}
                onChange={(e) => setRange({ [key]: e.target.value })}
              >
                {quality.quality_scale.map((choice) => (
                  <option key={choice.id} value={choice.id}>
                    {choice.label}
                  </option>
                ))}
              </select>
            </label>
          ))}
          {rangeProblem !== null && (
            <p role="alert" className="break-words text-xs text-danger">
              {rangeProblem}
            </p>
          )}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          className={BUTTON_PRIMARY}
          disabled={saving || rangeProblem !== null}
          onClick={() => void save()}
        >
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
    youtube_option_count: String(numbers.youtube_option_count),
  }
}

/** The YouTube cookies file: whether one is set, upload (replacing it) and remove, each taking
 * effect at once (not with the Save button). */
function YouTubeCookies() {
  const [isSet, setIsSet] = useState<boolean | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    let cancelled = false
    getDownloaderSettings()
      .then((data) => {
        if (!cancelled) setIsSet(data.youtube_cookies)
      })
      .catch((err) => {
        if (!cancelled) setError(errorDetail(err))
      })
    return () => {
      cancelled = true
    }
  }, [])

  async function run(change: () => Promise<Settings>) {
    setBusy(true)
    setError(null)
    try {
      setIsSet((await change()).youtube_cookies)
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid gap-x-6 gap-y-2 px-4 pb-4 md:grid-cols-[13rem_minmax(0,1fr)]">
      <div className="space-y-1">
        <p className="block text-sm font-semibold">YouTube cookies</p>
        <p className="text-xs text-muted">
          Signed in, YouTube lets age-restricted videos through and asks fewer “not a bot” checks.
          Export your youtube.com cookies from your browser as a cookies.txt file.
        </p>
      </div>
      <div className="min-w-0 space-y-2">
        <p role="status" className={`text-sm ${isSet ? 'text-success' : 'text-muted'}`}>
          {isSet === null ? 'Checking…' : isSet ? 'A cookies file is set.' : 'No cookies file.'}
        </p>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className={BUTTON_SECONDARY}
            disabled={busy || isSet === null}
            onClick={() => inputRef.current?.click()}
          >
            {isSet ? 'Replace…' : 'Upload…'}
          </button>
          {isSet && (
            <button
              type="button"
              className={BUTTON_SECONDARY}
              disabled={busy}
              onClick={() => void run(removeYouTubeCookies)}
            >
              Remove
            </button>
          )}
        </div>
        <input
          ref={inputRef}
          type="file"
          accept=".txt,text/plain"
          aria-label="YouTube cookies file"
          className="hidden"
          onChange={(event) => {
            const file = event.target.files?.[0]
            // Let the same file be picked again after a refusal.
            event.target.value = ''
            if (file) void run(() => uploadYouTubeCookies(file))
          }}
        />
        {error !== null && (
          <p role="alert" className="break-words text-xs text-danger">
            {error}
          </p>
        )}
      </div>
    </div>
  )
}
