import { describe, expect, it } from 'vitest'
import type { DownloadRequest, Sections } from './api'
import {
  anythingActive,
  badgeText,
  heardText,
  lengthDifference,
  parseUtc,
  speedText,
  stateText,
  triedText,
} from './requestText'

function request(overrides: Partial<DownloadRequest> = {}): DownloadRequest {
  return {
    id: 1,
    artist: 'a-ha',
    title: 'Take On Me',
    album: null,
    duration: 228,
    origin: 'discovery',
    state: 'queued',
    source: 'soulseek',
    attempt: null,
    attempts: [],
    unverified: [],
    progress: null,
    speed: null,
    error: null,
    created_at: '2026-12-22T12:00:00',
    finished_at: null,
    youtube_options: null,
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

describe('stateText while downloading', () => {
  const tried = { source: 'soulseek' as const, peer: 'p', file: 'f.mp3', quality: null, outcome: null }

  it('counts the tries once the first one failed', () => {
    expect(stateText(request({ state: 'downloading', attempts: [tried] }))).toBe('Downloading')
    const failed = { ...tried, outcome: 'turned down by the peer' }
    expect(stateText(request({ state: 'downloading', attempts: [failed, tried] }))).toBe('Downloading, try 2')
  })
})

describe('triedText', () => {
  it('names the peer, the quality and how it went', () => {
    expect(
      triedText({
        source: 'soulseek',
        peer: 'BigBob22',
        file: '01 - Take On Me.mp3',
        quality: 'MP3 320',
        outcome: 'turned down by the peer',
      }),
    ).toBe('BigBob22 · MP3 320 · turned down by the peer')
  })

  it('says an attempt still running is being tried', () => {
    expect(
      triedText({ source: 'soulseek', peer: 'BigBob22', file: 'x.flac', quality: null, outcome: null }),
    ).toBe('BigBob22 · trying now')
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

describe('anythingActive under Needs you', () => {
  it('keeps refreshing while a request with Unverified downloads still tries files', () => {
    expect(anythingActive({ ...empty, needs_you: [request({ state: 'downloading' })] })).toBe(true)
  })

  it('stops once the request only waits for the user', () => {
    expect(anythingActive({ ...empty, needs_you: [request({ state: 'ran-out' })] })).toBe(false)
  })
})

describe('heardText', () => {
  const file = { id: 1, file: 'a.mp3', quality: null, peer: 'p' }

  it('says what another recording sounds like', () => {
    const heard = { ...file, reason: 'another-recording' as const, heard_as: 'Nine Inch Nails – 999,999' }
    expect(heardText(heard)).toBe('Sounds like “Nine Inch Nails – 999,999”')
  })

  it('says when nobody could tell', () => {
    expect(heardText({ ...file, reason: 'unknown', heard_as: null })).toBe('Couldn’t tell what song this is')
  })
})

describe('badgeText', () => {
  it('is blank for none, the count up to nine, then 9+', () => {
    expect([0, 1, 9, 10].map(badgeText)).toEqual(['', '1', '9', '9+'])
  })
})

describe('searching', () => {
  it('names the source it searches', () => {
    expect(stateText(request({ state: 'searching' }))).toBe('Searching Soulseek')
    expect(stateText(request({ state: 'searching', source: 'youtube' }))).toBe('Searching YouTube')
  })
})

describe('lengthDifference', () => {
  it('calls a video within 2 seconds of the track the same length', () => {
    expect(lengthDifference(228, 228)).toEqual({ text: 'same length', close: true })
    expect(lengthDifference(230, 228)).toEqual({ text: 'same length', close: true })
    expect(lengthDifference(226.4, 228)).toEqual({ text: 'same length', close: true })
  })

  it('says how much longer or shorter it is', () => {
    expect(lengthDifference(244, 228)).toEqual({ text: '16 s longer', close: false })
    expect(lengthDifference(225, 228)).toEqual({ text: '3 s shorter', close: false })
  })

  it('counts minutes past a minute', () => {
    expect(lengthDifference(320, 228)).toEqual({ text: '1:32 longer', close: false })
  })

  it('says nothing when either length is unknown', () => {
    expect(lengthDifference(null, 228)).toBeNull()
    expect(lengthDifference(228, null)).toBeNull()
  })
})
