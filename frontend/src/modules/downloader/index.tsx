import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { trackLength } from '../../shared/trackLength'
import {
  cancelRequest,
  getRequests,
  pickRequest,
  type DownloadRequest,
  type Sections,
  type YouTubeOption,
} from './api'
import { anythingActive, lengthDifference, parseUtc, sourceLabel, speedText, stateText } from './requestText'

const POLL_INTERVAL_MS = 2000

/** The Downloader page: every Download request, in sections (Needs you, Active, Queued,
 * Finished in the last 7 days). Refreshes while anything runs or waits for a slot. */
export default function DownloaderPage() {
  const [sections, setSections] = useState<Sections | null>(null)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    try {
      setSections(await getRequests())
      setError(null)
    } catch (err) {
      setError(errorDetail(err))
    }
  }, [])

  useEffect(() => {
    void refresh()
  }, [refresh])

  const polling = sections !== null && anythingActive(sections)
  useEffect(() => {
    if (!polling) return
    const interval = setInterval(refresh, POLL_INTERVAL_MS)
    return () => clearInterval(interval)
  }, [polling, refresh])

  async function cancel(id: number) {
    try {
      await cancelRequest(id)
    } catch (err) {
      setError(errorDetail(err))
    }
    await refresh()
  }

  /** Pick a video (or a pasted link); a refused link is the caller's to show, so it throws. */
  async function pick(id: number, choice: { option_id: string } | { url: string }) {
    try {
      await pickRequest(id, choice)
    } finally {
      await refresh()
    }
  }

  return (
    <section className="space-y-8">
      <h1 className="text-2xl font-bold">Downloader</h1>
      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}
      {sections === null ? (
        !error && <p className="text-sm text-muted">Loading…</p>
      ) : (
        <>
          <Section title="Needs you" count={sections.needs_you.length}>
            <ul className="space-y-3">
              {sections.needs_you.map((r) => (
                <NeedsYouCard key={r.id} request={r} onCancel={cancel} onPick={pick} />
              ))}
            </ul>
          </Section>

          <Section title="Active" count={sections.active.length}>
            <List>
              {sections.active.map((r) => (
                <ActiveRow key={r.id} request={r} onCancel={cancel} />
              ))}
            </List>
          </Section>

          <Section title="Queued" count={sections.queued.length}>
            <List>
              {sections.queued.map((r) => (
                <Row key={r.id}>
                  <TrackName request={r} />
                  <CancelButton request={r} onCancel={cancel} />
                </Row>
              ))}
            </List>
          </Section>

          <Section title="Finished in the last 7 days" count={sections.finished.length}>
            <List>
              {sections.finished.map((r) => (
                <Row key={r.id}>
                  <TrackName request={r} />
                  <span
                    className={`min-w-0 text-xs md:max-w-[50%] md:text-right ${r.state === 'failed' ? 'text-danger' : 'text-muted'}`}
                  >
                    {stateText(r)}
                    {r.finished_at && <span className="text-muted"> · {when(r.finished_at)}</span>}
                  </span>
                </Row>
              ))}
            </List>
          </Section>
        </>
      )}
    </section>
  )
}

function when(iso: string): string {
  return parseUtc(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

function Section({ title, count, children }: { title: string; count: number; children: ReactNode }) {
  return (
    <div>
      <h2 className="mb-2 text-sm font-semibold">
        {title} <span className="text-muted">{count}</span>
      </h2>
      {count === 0 ? <p className="text-sm text-muted">Nothing here.</p> : children}
    </div>
  )
}

function List({ children }: { children: ReactNode }) {
  return <ul className="divide-y divide-line rounded-lg border border-line bg-raised">{children}</ul>
}

function Row({ children }: { children: ReactNode }) {
  return (
    <li className="flex flex-col gap-2 px-4 py-2 md:flex-row md:items-center md:justify-between md:gap-4">
      {children}
    </li>
  )
}

function TrackName({ request }: { request: DownloadRequest }) {
  const details = [request.artist, request.album, trackLength(request.duration)].filter(Boolean)
  return (
    <div className="min-w-0 md:flex-1">
      <div className="flex min-w-0 items-center gap-2">
        <span className="truncate text-sm font-semibold">{request.title}</span>
        <span className="shrink-0 rounded border border-line px-1 text-[10px] uppercase tracking-wide text-muted">
          {sourceLabel(request.origin)}
        </span>
      </div>
      <div className="truncate text-xs text-muted">{details.join(' · ')}</div>
    </div>
  )
}

function ActiveRow({ request, onCancel }: { request: DownloadRequest; onCancel: (id: number) => void }) {
  const attempt = request.attempt
  const where = [request.state === 'queued-remote' ? null : attempt?.peer, attempt?.quality].filter(Boolean)
  return (
    <Row>
      <TrackName request={request} />
      <div className="min-w-0 text-xs md:flex-1">
        <div className="mb-1 flex justify-between gap-2 text-muted">
          <span className="truncate">{[stateText(request), ...where].join(' · ')}</span>
          <span className="shrink-0">{speedText(request.speed)}</span>
        </div>
        {request.progress !== null && (
          <div
            role="progressbar"
            aria-label={`${request.title} downloaded`}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(request.progress * 100)}
            className="h-1.5 w-full overflow-hidden rounded bg-line"
          >
            <div className="h-full bg-accent" style={{ width: `${Math.round(request.progress * 100)}%` }} />
          </div>
        )}
      </div>
      <CancelButton request={request} onCancel={onCancel} />
    </Row>
  )
}

function CancelButton({ request, onCancel }: { request: DownloadRequest; onCancel: (id: number) => void }) {
  return (
    <button
      type="button"
      className={`${BUTTON_SECONDARY} self-start md:self-auto`}
      aria-label={`Cancel ${request.title}`}
      onClick={() => onCancel(request.id)}
    >
      Cancel
    </button>
  )
}

type PickChoice = { option_id: string } | { url: string }

/** A request that needs the user: its YouTube videos to Pick from (each linking to the video),
 * a box for a link of their own, and Cancel. */
function NeedsYouCard({
  request,
  onCancel,
  onPick,
}: {
  request: DownloadRequest
  onCancel: (id: number) => void
  onPick: (id: number, choice: PickChoice) => Promise<void>
}) {
  const waiting = request.state === 'waiting-for-pick'
  const options = request.youtube_options ?? []
  const [pickError, setPickError] = useState<string | null>(null)

  function pickOption(option: YouTubeOption) {
    setPickError(null)
    onPick(request.id, { option_id: option.id }).catch((err) => setPickError(errorDetail(err)))
  }
  return (
    <li className="space-y-3 rounded-lg border border-accent/60 bg-raised px-4 py-3">
      <div className="flex items-start justify-between gap-3">
        <TrackName request={request} />
        <CancelButton request={request} onCancel={onCancel} />
      </div>
      {waiting ? (
        <>
          <p className="text-xs text-muted">
            {options.length > 0 ? 'Pick one from YouTube, or paste a link.' : 'Paste a link to the song on YouTube.'}
          </p>
          {(pickError ?? request.error) && (
            <p role="alert" className="text-xs text-danger">
              {pickError ?? request.error}
            </p>
          )}
          {options.length > 0 && (
            <ul className="divide-y divide-line">
              {options.map((option) => (
                <YouTubeRow
                  key={option.id}
                  option={option}
                  request={request}
                  onPick={() => pickOption(option)}
                />
              ))}
            </ul>
          )}
          <PasteLink request={request} onPick={onPick} />
        </>
      ) : (
        <p className="text-xs text-muted">{stateText(request)}</p>
      )}
    </li>
  )
}

function YouTubeRow({
  option,
  request,
  onPick,
}: {
  option: YouTubeOption
  request: DownloadRequest
  onPick: () => void
}) {
  const off = lengthDifference(option.duration, request.duration)
  return (
    <li className="flex items-center gap-3 py-2">
      {option.thumbnail ? (
        <img
          src={option.thumbnail}
          alt=""
          loading="lazy"
          referrerPolicy="no-referrer"
          className="aspect-video w-20 shrink-0 rounded bg-fg/10 object-cover"
        />
      ) : (
        <div className="aspect-video w-20 shrink-0 rounded bg-fg/10" />
      )}
      <div className="min-w-0 flex-1">
        <a
          href={option.url}
          target="_blank"
          rel="noreferrer"
          className="line-clamp-2 text-sm break-words hover:underline"
        >
          {option.title} <span aria-hidden="true">↗</span>
        </a>
        <div className="flex flex-wrap items-center gap-x-1 text-xs text-muted">
          {option.channel && <span className="truncate">{option.channel}</span>}
          {option.music && <span className="rounded bg-fg/10 px-1">YouTube Music</span>}
          {option.duration !== null && <span>· {trackLength(option.duration)}</span>}
          {off && <span className={off.close ? 'text-success' : 'text-warning'}>· {off.text}</span>}
        </div>
      </div>
      <button
        type="button"
        className={`${BUTTON_PRIMARY} shrink-0`}
        aria-label={`Pick ${option.title}`}
        onClick={onPick}
      >
        Pick
      </button>
    </li>
  )
}

function PasteLink({
  request,
  onPick,
}: {
  request: DownloadRequest
  onPick: (id: number, choice: PickChoice) => Promise<void>
}) {
  const [link, setLink] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    try {
      await onPick(request.id, { url: link })
      setError(null)
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="space-y-1">
      <div className="flex gap-2">
        <input
          type="text"
          inputMode="url"
          value={link}
          onChange={(e) => setLink(e.target.value)}
          placeholder="None of these? Paste a YouTube link"
          aria-label={`YouTube link for ${request.title}`}
          className={`${INPUT} min-w-0 flex-1`}
        />
        <button type="submit" className={BUTTON_SECONDARY} disabled={busy || link.trim() === ''}>
          Pick
        </button>
      </div>
      {error && (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      )}
    </form>
  )
}
