import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { BUTTON_SECONDARY } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { FloatingPlayer, type PreviewTrack } from '../../shared/FloatingPlayer'
import { useEnabledModules } from '../../shared/modules'
import { trackLength } from '../../shared/trackLength'
import {
  cancelRequest,
  discard,
  getRequests,
  letThrough,
  pickRequest,
  tryAgain,
  unverifiedAudioUrl,
  type DownloadRequest,
  type Sections,
  type UnverifiedDownload,
} from './api'
import { importerOffNote } from './importerOff'
import { announceNeedsYou } from './needsYou'
import { NeedsYouCard, requestElementId, type PickChoice } from './NeedsYouCard'
import { PasteBox } from './PasteBox'
import { anythingActive, parseUtc, sourceLabel, speedText, stateText, triedText } from './requestText'

const POLL_INTERVAL_MS = 2000

/** The Downloader page: every Download request, in sections (Needs you, Active, Queued,
 * Finished in the last 7 days). Refreshes while anything runs or waits for a slot. */
export default function DownloaderPage() {
  const [sections, setSections] = useState<Sections | null>(null)
  const [error, setError] = useState<string | null>(null)
  // The page's one player, on an Unverified download (`playing` is its id).
  const [player, setPlayer] = useState<PreviewTrack | null>(null)
  const [playing, setPlaying] = useState<number | null>(null)
  // The request a refused pasted link is already on its way as, pointed at.
  const [highlighted, setHighlighted] = useState<number | null>(null)
  const importerNote = importerOffNote(useEnabledModules())

  const refresh = useCallback(async () => {
    try {
      const loaded = await getRequests()
      setSections(loaded)
      announceNeedsYou(loaded.needs_you.length)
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

  async function act(action: () => Promise<void>) {
    try {
      await action()
    } catch (err) {
      setError(errorDetail(err))
    }
    await refresh()
  }
  const cancel = (id: number) => act(() => cancelRequest(id))

  function play(request: DownloadRequest, file: UnverifiedDownload) {
    setPlaying(file.id)
    setPlayer({
      key: `unverified-${file.id}`,
      src: unverifiedAudioUrl(request.id, file.id),
      fileName: file.file,
      title: file.file,
      artist: [request.artist, request.title].filter(Boolean).join(' – ') || null,
    })
  }
  function closePlayer() {
    setPlayer(null)
    setPlaying(null)
  }
  /** Let through or Discard: the file leaves the page, so the player stops if it was on it. */
  function settle(file: UnverifiedDownload, action: () => Promise<void>) {
    if (playing === file.id) closePlayer()
    void act(action)
  }
  const retry = (id: number) => act(() => tryAgain(id))

  function pointAt(id: number) {
    setHighlighted(id)
    document.getElementById(requestElementId(id))?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }

  /** Pick a video (or a pasted link); a refused link is the caller's to show, so it throws. */
  async function pick(id: number, choice: PickChoice) {
    try {
      await pickRequest(id, choice)
    } finally {
      await refresh()
    }
  }

  return (
    <section className={`space-y-8 ${player ? 'pb-36 md:pb-28' : ''}`}>
      <h1 className="text-2xl font-bold">Downloader</h1>
      {importerNote && (
        <p data-importer-off className="rounded border border-line bg-raised px-4 py-3 text-sm text-muted">
          {importerNote}
        </p>
      )}
      <PasteBox
        onMade={async () => {
          setHighlighted(null)
          await refresh()
        }}
        onOnItsWay={pointAt}
      />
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
                <NeedsYouCard
                  key={r.id}
                  request={r}
                  head={
                    <>
                      <TrackName request={r} />
                      <CancelButton request={r} onCancel={cancel} />
                    </>
                  }
                  tried={<WhatWasTried request={r} />}
                  onLetThrough={(req, file) => settle(file, () => letThrough(req.id, file.id))}
                  onDiscard={(req, file) => settle(file, () => discard(req.id, file.id))}
                  onPick={pick}
                  playingId={playing}
                  onPlay={play}
                  highlighted={highlighted === r.id}
                />
              ))}
            </ul>
          </Section>

          <Section title="Active" count={sections.active.length}>
            <List>
              {sections.active.map((r) => (
                <ActiveRow key={r.id} request={r} onCancel={cancel} highlighted={highlighted === r.id} />
              ))}
            </List>
          </Section>

          <Section title="Queued" count={sections.queued.length}>
            <List>
              {sections.queued.map((r) => (
                <Row key={r.id} id={r.id} highlighted={highlighted === r.id}>
                  <TrackName request={r} />
                  <CancelButton request={r} onCancel={cancel} />
                </Row>
              ))}
            </List>
          </Section>

          <Section title="Finished in the last 7 days" count={sections.finished.length}>
            <List>
              {sections.finished.map((r) => (
                <Row key={r.id} below={<WhatWasTried request={r} />}>
                  <TrackName request={r} />
                  <span
                    className={`min-w-0 text-xs md:max-w-[50%] md:text-right ${r.state === 'failed' ? 'text-danger' : 'text-muted'}`}
                  >
                    {stateText(r)}
                    {r.finished_at && <span className="text-muted"> · {when(r.finished_at)}</span>}
                  </span>
                  {r.state === 'failed' && (
                    <button
                      type="button"
                      className={`${BUTTON_SECONDARY} self-start md:self-auto`}
                      aria-label={`Try ${r.title} again`}
                      onClick={() => void retry(r.id)}
                    >
                      Try again
                    </button>
                  )}
                </Row>
              ))}
            </List>
          </Section>
        </>
      )}
      {player && <FloatingPlayer track={player} onClose={closePlayer} />}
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

function Row({
  children,
  below,
  id,
  highlighted = false,
}: {
  children: ReactNode
  below?: ReactNode
  /** The request's id, for scrolling to its row. */
  id?: number
  highlighted?: boolean
}) {
  return (
    <li
      id={id === undefined ? undefined : requestElementId(id)}
      className={`px-4 py-2 ${highlighted ? 'rounded-lg ring-2 ring-accent' : ''}`}
    >
      <div className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between md:gap-4">
        {children}
      </div>
      {below}
    </li>
  )
}

/** The files a request tried, collapsed; nothing when it tried none. */
function WhatWasTried({ request }: { request: DownloadRequest }) {
  if (request.attempts.length === 0) return null
  return (
    <details className="mt-1 text-xs">
      <summary className="cursor-pointer text-muted">What was tried ({request.attempts.length})</summary>
      <ol className="mt-1 list-decimal space-y-0.5 pl-5">
        {request.attempts.map((tried, i) => (
          <li key={i} className="min-w-0 break-words">
            <span className="font-medium">{tried.file}</span>
            <span className={tried.outcome ? 'text-muted' : 'text-fg'}> · {triedText(tried)}</span>
          </li>
        ))}
      </ol>
    </details>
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

function ActiveRow({
  request,
  onCancel,
  highlighted,
}: {
  request: DownloadRequest
  onCancel: (id: number) => void
  highlighted: boolean
}) {
  const attempt = request.attempt
  const where = [request.state === 'queued-remote' ? null : attempt?.peer, attempt?.quality].filter(Boolean)
  return (
    <Row id={request.id} highlighted={highlighted} below={<WhatWasTried request={request} />}>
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
