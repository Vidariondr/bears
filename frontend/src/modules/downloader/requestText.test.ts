import { describe, expect, it } from 'vitest'
import type { DownloadRequest, Sections } from './api'
import { anythingActive, parseUtc, speedText, stateText } from './requestText'

function request(overrides: Partial<DownloadRequest> = {}): DownloadRequest {
  return {
    id: 1,
    artist: 'a-ha',
    title: 'Take On Me',
    album: null,
    duration: 228,
    origin: 'discovery',
    state: 'queued',
    attempt: null,
    progress: null,
    speed: null,
    error: null,
    created_at: '2026-12-22T12:00:00',
    finished_at: null,
    ...overrides,
  }
}

const empty: Sections = { needs_you: [], active: [], queued: [], finished: [] }

describe('stateText', () => {
  it('names the peer whose queue the file waits in', () => {
    const attempt = { peer: 'BigBob22', file: '01 - Take On Me.mp3', quality: 'MP3 320' }
    expect(stateText(request({ state: 'queued-remote', attempt }))).toBe('In BigBob22’s queue')
  })

  it('shows a failed request’s reason', () => {
    expect(stateText(request({ state: 'failed', error: 'Nothing found on Soulseek.' }))).toBe(
      'Nothing found on Soulseek.',
    )
  })
})

describe('speedText', () => {
  it('uses MB/s from a megabyte a second, kB/s below', () => {
    expect(speedText(1_500_000)).toBe('1.5 MB/s')
    expect(speedText(350_400)).toBe('350 kB/s')
  })

  it('is blank while there is no speed', () => {
    expect(speedText(null)).toBe('')
    expect(speedText(0)).toBe('')
  })
})

describe('anythingActive', () => {
  it('is true while a request runs or waits for a slot', () => {
    expect(anythingActive({ ...empty, active: [request({ state: 'searching' })] })).toBe(true)
    expect(anythingActive({ ...empty, queued: [request()] })).toBe(true)
  })

  it('is false when everything has finished or waits for the user', () => {
    const finished = [request({ state: 'sent' })]
    const needsYou = [request({ state: 'waiting-for-pick' })]
    expect(anythingActive({ ...empty, finished, needs_you: needsYou })).toBe(false)
  })
})

describe('parseUtc', () => {
  it('reads a time without an offset as UTC', () => {
    expect(parseUtc('2026-12-22T12:00:00').toISOString()).toBe('2026-12-22T12:00:00.000Z')
    expect(parseUtc('2026-12-22T12:00:00Z').toISOString()).toBe('2026-12-22T12:00:00.000Z')
  })
})
