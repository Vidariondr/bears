import { describe, expect, it } from 'vitest'
import { lastScanned, readingProgress, scanChanges, tracklistsProgress } from './scanText'

describe('the Getting tracklists line', () => {
  it('shows albums done out of the total', () => {
    expect(tracklistsProgress({ done: 40, total: 190 })).toBe('Getting tracklists · 40 of 190')
  })

  it('has no count before the job has counted', () => {
    expect(tracklistsProgress({ done: 0, total: null })).toBe('Getting tracklists…')
  })
})

describe('when the last scan finished', () => {
  const now = new Date(2026, 11, 19, 18, 30)

  it('is the time alone for a scan today', () => {
    expect(lastScanned(new Date(2026, 11, 19, 14, 2), now)).toBe('Last scanned 14:02')
  })

  it('names the day for an older scan', () => {
    expect(lastScanned(new Date(2026, 11, 3, 9, 5), now)).toBe('Last scanned 3 Dec, 09:05')
  })
})

describe('what the last scan changed', () => {
  it('counts added, removed and changed tracks', () => {
    expect(scanChanges({ added: 3, removed: 1, changed: 2 })).toBe('3 added, 1 removed, 2 changed')
  })

  it('groups thousands', () => {
    expect(scanChanges({ added: 30112, removed: 0, changed: 0 })).toBe('30,112 added, 0 removed, 0 changed')
  })
})

describe('the first-scan banner', () => {
  it('shows files read out of the total', () => {
    expect(readingProgress({ done: 12340, total: 30112 })).toBe('Reading your library: 12,340 / 30,112 files')
  })

  it('says it is reading while the total is unknown', () => {
    expect(readingProgress({ done: 0, total: null })).toBe('Reading your library…')
  })
})
