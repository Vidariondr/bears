import { trackLength } from '../../shared/trackLength'
import type { DownloadRequest, RequestSource, Sections, TriedFile, UnverifiedDownload } from './api'

const SOURCE_LABELS: Record<RequestSource, string> = {
  redownload: 'Redownload',
  missing: 'Missing track',
  discovery: 'Discovery',
  pasted: 'Pasted link',
}

/** Where the request came from, as its tag shows it. */
export function sourceLabel(source: RequestSource): string {
  return SOURCE_LABELS[source]
}

/** What a request is doing or how it ended, in a few words. */
export function stateText(request: DownloadRequest): string {
  switch (request.state) {
    case 'queued':
      return 'Queued'
    case 'searching':
      return request.source === 'youtube' ? 'Searching YouTube' : 'Searching Soulseek'
    case 'queued-remote':
      return request.attempt?.peer ? `In ${request.attempt.peer}’s queue` : 'In the peer’s queue'
    case 'downloading':
      return request.attempts.length > 1 ? `Downloading, try ${request.attempts.length}` : 'Downloading'
    case 'verifying':
      return 'Checking the file'
    case 'waiting-for-pick':
      return 'Waiting for a pick'
    case 'ran-out':
      return 'Nothing more to try'
    case 'sent':
      return 'Sent to the importer'
    case 'failed':
      return request.error ?? 'Failed'
    case 'cancelled':
      return 'Cancelled'
  }
}

/** How a YouTube video's length compares to the track's: "same length" within 2 seconds, else
 * "16 s longer" / "1:32 shorter"; null when either isn't known. */
export function lengthDifference(
  video: number | null,
  track: number | null,
): { text: string; close: boolean } | null {
  if (video == null || track == null) return null
  const off = Math.round(video - track)
  if (Math.abs(off) <= 2) return { text: 'same length', close: true }
  const amount = Math.abs(off) < 60 ? `${Math.abs(off)} s` : trackLength(Math.abs(off))
  return { text: `${amount} ${off > 0 ? 'longer' : 'shorter'}`, close: false }
}

/** One line of "What was tried": where the file came from, its quality, and how it went. */
export function triedText(tried: TriedFile): string {
  const from = tried.source === 'youtube' ? 'YouTube' : tried.peer
  return [from, tried.quality, tried.outcome ?? 'trying now'].filter(Boolean).join(' · ')
}

/** "1.4 MB/s", "350 kB/s"; blank when unknown. */
export function speedText(bytesPerSecond: number | null): string {
  if (!bytesPerSecond) return ''
  if (bytesPerSecond >= 1_000_000) return `${(bytesPerSecond / 1_000_000).toFixed(1)} MB/s`
  return `${Math.max(1, Math.round(bytesPerSecond / 1000))} kB/s`
}

const RUNNING: DownloadRequest['state'][] = ['searching', 'queued-remote', 'downloading', 'verifying']

/** Whether the page should keep refreshing: something is running (a request under Needs you
 * may still be trying other files) or waiting for a slot. */
export function anythingActive(sections: Sections): boolean {
  return (
    sections.active.length > 0 ||
    sections.queued.length > 0 ||
    sections.needs_you.some((r) => RUNNING.includes(r.state))
  )
}

/** What a file that wasn't confirmed sounds like, in a few words. */
export function heardText(unverified: UnverifiedDownload): string {
  return unverified.heard_as ? `Sounds like “${unverified.heard_as}”` : 'Couldn’t tell what song this is'
}

/** The nav badge's text: blank for none, "9+" past nine. */
export function badgeText(count: number): string {
  if (count <= 0) return ''
  return count > 9 ? '9+' : String(count)
}

/** The backend's times are UTC without an offset. */
export function parseUtc(iso: string): Date {
  return new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`)
}
