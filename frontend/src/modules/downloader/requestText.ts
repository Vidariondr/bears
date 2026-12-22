import type { DownloadRequest, RequestSource, Sections, TriedFile } from './api'

const SOURCE_LABELS: Record<RequestSource, string> = {
  redownload: 'Redownload',
  missing: 'Missing track',
  discovery: 'Discovery',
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
      return 'Searching Soulseek'
    case 'queued-remote':
      return request.attempt?.peer ? `In ${request.attempt.peer}’s queue` : 'In the peer’s queue'
    case 'downloading':
      return request.attempts.length > 1 ? `Downloading, try ${request.attempts.length}` : 'Downloading'
    case 'verifying':
      return 'Checking the file'
    case 'waiting-for-pick':
      return 'Waiting for a pick'
    case 'sent':
      return 'Sent to the importer'
    case 'failed':
      return request.error ?? 'Failed'
    case 'cancelled':
      return 'Cancelled'
  }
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

/** Whether the page should keep refreshing: something is running or waiting for a slot. */
export function anythingActive(sections: Sections): boolean {
  return sections.active.length > 0 || sections.queued.length > 0
}

/** The backend's times are UTC without an offset. */
export function parseUtc(iso: string): Date {
  return new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`)
}
