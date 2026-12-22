import type { ReactNode } from 'react'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from '../../shared/controls'
import type { DownloadRequest, UnverifiedDownload } from './api'
import { heardText, stateText } from './requestText'

const STILL_TRYING: DownloadRequest['state'][] = ['searching', 'queued-remote', 'downloading', 'verifying']

/** One request under Needs you: its downloaded files that weren't confirmed as the song (Let
 * through or Discard each), what it's doing meanwhile, and what was tried. `head` is the track
 * and its Cancel button; `tried` the collapsed "What was tried". */
export function NeedsYouCard({
  request,
  head,
  tried,
  onLetThrough,
  onDiscard,
}: {
  request: DownloadRequest
  head: ReactNode
  tried: ReactNode
  onLetThrough: (request: DownloadRequest, file: UnverifiedDownload) => void
  onDiscard: (request: DownloadRequest, file: UnverifiedDownload) => void
}) {
  const status = STILL_TRYING.includes(request.state)
    ? `Still trying Soulseek: ${stateText(request).toLowerCase()}`
    : request.state === 'ran-out'
      ? 'Nothing more to try: let one through, or discard them all.'
      : null
  return (
    <li className="rounded-lg border border-accent bg-raised px-4 py-3">
      <div className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between md:gap-4">{head}</div>
      {request.unverified.length > 0 && (
        <div className="mt-3">
          <h3 className="text-xs font-semibold">Downloaded, but not confirmed as this song</h3>
          <ul className="mt-1 divide-y divide-line">
            {request.unverified.map((file) => (
              <UnverifiedRow
                key={file.id}
                file={file}
                onLetThrough={() => onLetThrough(request, file)}
                onDiscard={() => onDiscard(request, file)}
              />
            ))}
          </ul>
        </div>
      )}
      {status && <p className="mt-2 text-xs text-muted">{status}</p>}
      {tried}
    </li>
  )
}

function UnverifiedRow({
  file,
  onLetThrough,
  onDiscard,
}: {
  file: UnverifiedDownload
  onLetThrough: () => void
  onDiscard: () => void
}) {
  const details = [file.quality, file.peer && `from ${file.peer}`].filter(Boolean).join(' · ')
  return (
    <li className="flex flex-col gap-2 py-2 md:flex-row md:items-center md:justify-between md:gap-4">
      <div className="min-w-0 text-xs">
        <div className="break-words text-sm font-medium">{file.file}</div>
        {details && <div className="text-muted">{details}</div>}
        <div className="text-warning">{heardText(file)}</div>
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
