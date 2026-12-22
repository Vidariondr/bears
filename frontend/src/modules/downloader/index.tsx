import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { BUTTON_SECONDARY } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { trackLength } from '../../shared/trackLength'
import { cancelRequest, getRequests, type DownloadRequest, type Sections } from './api'
import { anythingActive, parseUtc, sourceLabel, speedText, stateText } from './requestText'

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
            <List>
              {sections.needs_you.map((r) => (
                <Row key={r.id}>
                  <TrackName request={r} />
                  <span className="text-xs text-muted">{stateText(r)}</span>
                  <CancelButton request={r} onCancel={cancel} />
                </Row>
              ))}
            </List>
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
