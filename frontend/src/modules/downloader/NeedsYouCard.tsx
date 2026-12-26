import { useState, type FormEvent, type ReactNode } from 'react'
import { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { trackLength } from '../../shared/trackLength'
import { isPreviewable } from '../../shared/formats'
import type { DownloadRequest, UnverifiedDownload, YouTubeOption } from './api'
import { heardText, lengthDifference, stateText } from './requestText'

const STILL_TRYING: DownloadRequest['state'][] = ['searching', 'queued-remote', 'downloading', 'verifying']

export type PickChoice = { option_id: string } | { url: string }

/** The element id of a request's card or row on the page, for scrolling to it. */
export function requestElementId(id: number): string {
  return `download-${id}`
}

/** One request under Needs you: its downloaded files that weren't confirmed as the song (Let
 * through or Discard each), its YouTube videos to Pick from once it waits for a pick (with a box
 * for a link of the user's own), what it's doing meanwhile, and what was tried. `head` is the
 * track and its Cancel button; `tried` the collapsed "What was tried". */
export function NeedsYouCard({
  request,
  head,
  tried,
  onLetThrough,
  onDiscard,
  onPick,
  playingId,
  onPlay,
  highlighted = false,
}: {
  request: DownloadRequest
  head: ReactNode
  /** Pointed at: a pasted link was refused because this request already has it on its way. */
  highlighted?: boolean
  tried: ReactNode
  /** The Unverified download in the page's player, if any. */
  playingId: number | null
  /** Open the page's player on this file (from the start). */
  onPlay: (request: DownloadRequest, file: UnverifiedDownload) => void
  onLetThrough: (request: DownloadRequest, file: UnverifiedDownload) => void
  onDiscard: (request: DownloadRequest, file: UnverifiedDownload) => void
  /** Rejects with the reason a Pick was refused, for the card to show. */
  onPick: (id: number, choice: PickChoice) => Promise<void>
}) {
  const status = STILL_TRYING.includes(request.state)
    ? `Still trying Soulseek: ${stateText(request).toLowerCase()}`
    : request.state === 'ran-out'
      ? 'Nothing more to try: let one through, or discard them all.'
      : null
  return (
    <li
      id={requestElementId(request.id)}
      className={`rounded-lg border border-accent bg-raised px-4 py-3 ${highlighted ? 'ring-2 ring-accent' : ''}`}
    >
      <div className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between md:gap-4">{head}</div>
      {request.unverified.length > 0 && (
        <div className="mt-3">
          <h3 className="text-xs font-semibold">Downloaded, but not confirmed as this song</h3>
          <ul className="mt-1 divide-y divide-line">
            {request.unverified.map((file) => (
              <UnverifiedRow
                key={file.id}
                file={file}
                playing={playingId === file.id}
                onPlay={() => onPlay(request, file)}
                onLetThrough={() => onLetThrough(request, file)}
                onDiscard={() => onDiscard(request, file)}
              />
            ))}
          </ul>
        </div>
      )}
      {request.state === 'waiting-for-pick' && <YouTubePick request={request} onPick={onPick} />}
      {status && <p className="mt-2 text-xs text-muted">{status}</p>}
      {tried}
    </li>
  )
}

function UnverifiedRow({
  file,
  playing,
  onPlay,
  onLetThrough,
  onDiscard,
}: {
  file: UnverifiedDownload
  playing: boolean
  onPlay: () => void
  onLetThrough: () => void
  onDiscard: () => void
}) {
  const details = [file.quality, file.peer && `from ${file.peer}`].filter(Boolean).join(' · ')
  return (
    <li className="flex flex-col gap-2 py-2 md:flex-row md:items-center md:justify-between md:gap-4">
      <div className="flex min-w-0 items-start gap-2 text-xs">
        <PlayButton file={file} playing={playing} onPlay={onPlay} />
        <div className="min-w-0">
          <div className="break-words text-sm font-medium">{file.file}</div>
          {details && <div className="text-muted">{details}</div>}
          <div className="text-warning">{heardText(file)}</div>
          {playing && <div className="font-semibold">Playing</div>}
        </div>
      </div>
      <div className="flex shrink-0 gap-2">
        <button type="button" className={BUTTON_SECONDARY} aria-label={`Discard ${file.file}`} onClick={onDiscard}>
          Discard
        </button>
        <button type="button" className={BUTTON_PRIMARY} aria-label={`Let ${file.file} through`} onClick={onLetThrough}>
          Let through
        </button>
      </div>
    </li>
  )
}

/** ▶ to hear the file in the page's player; disabled, saying why, for a format the browser
 * can't play. The playing file's button shows ❚❚ and is pressed. */
function PlayButton({ file, playing, onPlay }: { file: UnverifiedDownload; playing: boolean; onPlay: () => void }) {
  const playable = isPreviewable(file.file)
  const label = playable
    ? `Play ${file.file}`
    : `Your browser can't play ${file.file.split('.').pop()?.toUpperCase() ?? 'this format'}`
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      aria-pressed={playable ? playing : undefined}
      disabled={!playable}
      onClick={onPlay}
      className={`flex size-7 shrink-0 items-center justify-center rounded-full text-xs hover:bg-fg/10 disabled:cursor-not-allowed disabled:opacity-40 ${
        playing ? 'text-accent' : 'text-muted hover:text-fg'
      }`}
    >
      <span aria-hidden="true">{playing ? '❚❚' : '▶'}</span>
    </button>
  )
}

/** A request waiting for a pick: its YouTube videos (each linking to the video) and a box for a
 * link of the user's own. */
function YouTubePick({
  request,
  onPick,
}: {
  request: DownloadRequest
  onPick: (id: number, choice: PickChoice) => Promise<void>
}) {
  const options = request.youtube_options ?? []
  const [pickError, setPickError] = useState<string | null>(null)

  function pickOption(option: YouTubeOption) {
    setPickError(null)
    onPick(request.id, { option_id: option.id }).catch((err) => setPickError(errorDetail(err)))
  }
  return (
    <div className="mt-3 space-y-3">
      {request.origin !== 'pasted' && (
        <p className="text-xs text-muted">
          {options.length > 0 ? 'Pick one from YouTube, or paste a link.' : 'Paste a link to the song on YouTube.'}
        </p>
      )}
      {(pickError ?? request.error) && (
        <p role="alert" className="text-xs text-danger">
          {pickError ?? request.error}
        </p>
      )}
      {options.length > 0 && (
        <ul className="divide-y divide-line">
          {options.map((option) => (
            <YouTubeRow key={option.id} option={option} request={request} onPick={() => pickOption(option)} />
          ))}
        </ul>
      )}
      <PasteLink
        request={request}
        onPick={onPick}
        placeholder={
          options.length > 0
            ? 'None of these? Paste a YouTube link'
            : request.origin === 'pasted'
              ? 'Paste another YouTube link'
              : 'Paste a YouTube link'
        }
      />
    </div>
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
  placeholder,
}: {
  request: DownloadRequest
  onPick: (id: number, choice: PickChoice) => Promise<void>
  placeholder: string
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
          placeholder={placeholder}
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
