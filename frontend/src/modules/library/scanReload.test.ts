import { describe, expect, it } from 'vitest'
import type { ScanState } from './api'
import { PATCH_EVERY_MS, patchIsDue, scanFraction, scanListAction, showsFirstScan } from './scanReload'

const idle: ScanState = {
  running: false,
  progress: null,
  started_at: '2026-12-30T20:00:00Z',
  finished_at: '2026-12-30T20:10:00Z',
  added: 0,
  removed: 0,
  changed: 0,
  unreadable: 0,
  unreadable_paths: [],
  first_scan_done: true,
  tracklists: null,
}
const firstScan: ScanState = {
  ...idle,
  running: true,
  finished_at: null,
  first_scan_done: false,
  progress: { done: 200, total: 3200, text: '' },
}
const tracklists = (done: number): ScanState => ({ ...idle, tracklists: { done, total: 1600, text: '' } })

describe('what a scan-state poll does to the album list', () => {
  it('does nothing on the first poll: the list loads on its own', () => {
    expect(scanListAction(null, firstScan)).toBe('none')
  })

  it('never reloads while the first scan reads more files', () => {
    const further = { ...firstScan, progress: { done: 300, total: 3200, text: '' } }
    expect(scanListAction(firstScan, further)).toBe('none')
  })

  it('reloads once the first scan has read the files', () => {
    expect(scanListAction(firstScan, { ...idle, tracklists: { done: 0, total: null, text: '' } })).toBe('reload')
  })

  it('never reloads while a later scan runs, then reloads when it finishes', () => {
    const later = { ...idle, running: true, progress: { done: 10, total: null, text: '' } }
    expect(scanListAction(idle, later)).toBe('none')
    expect(scanListAction(later, { ...later, progress: { done: 20, total: null, text: '' } })).toBe('none')
    expect(scanListAction(later, { ...idle, finished_at: '2026-12-30T21:10:00Z' })).toBe('reload')
  })

  it('reloads after a scan that failed or was stopped: its batches are in', () => {
    const later = { ...idle, running: true, progress: { done: 10, total: null, text: '' } }
    expect(scanListAction(later, idle)).toBe('reload')
  })

  it('refreshes the shown rows as tracklists arrive, without reloading', () => {
    expect(scanListAction(tracklists(4), tracklists(5))).toBe('patch')
    expect(scanListAction(idle, tracklists(0))).toBe('patch')
  })

  it('leaves the list alone when nothing moved', () => {
    expect(scanListAction(tracklists(5), tracklists(5))).toBe('none')
    expect(scanListAction(idle, idle)).toBe('none')
  })

  it('reloads once Getting tracklists has finished', () => {
    expect(scanListAction(tracklists(1600), idle)).toBe('reload')
  })
})

describe('the first-scan progress screen', () => {
  it('shows while the first scan runs', () => {
    expect(showsFirstScan(firstScan)).toBe(true)
  })

  it("doesn't show before the scan state is known, after the first scan, or when no scan runs", () => {
    expect(showsFirstScan(null)).toBe(false)
    expect(showsFirstScan({ ...firstScan, first_scan_done: true })).toBe(false)
    expect(showsFirstScan({ ...firstScan, running: false })).toBe(false)
  })

  it('fills its bar by files read, and has none while the total is unknown', () => {
    expect(scanFraction({ done: 800, total: 3200 })).toBe(0.25)
    expect(scanFraction({ done: 5, total: null })).toBeNull()
    expect(scanFraction({ done: 0, total: 0 })).toBeNull()
    expect(scanFraction(null)).toBeNull()
  })
})

describe('the row refresh during Getting tracklists', () => {
  it('runs at once the first time, then at most every few seconds', () => {
    expect(patchIsDue(null, 1000)).toBe(true)
    expect(patchIsDue(1000, 1000 + PATCH_EVERY_MS - 1)).toBe(false)
    expect(patchIsDue(1000, 1000 + PATCH_EVERY_MS)).toBe(true)
  })
})
