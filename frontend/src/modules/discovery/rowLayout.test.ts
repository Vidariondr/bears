import { describe, expect, it } from 'vitest'
import type { RowSetting } from './api'
import { moveRow, toggleHidden } from './rowLayout'

const ROWS: RowSetting[] = [
  { series: 'weekly-exploration', name: 'Weekly Exploration', hidden: false },
  { series: 'weekly-jams', name: 'Weekly Jams', hidden: false },
  { series: 'daily-jams', name: 'Daily Jams', hidden: true },
]

const order = (rows: RowSetting[]) => rows.map((row) => row.series)

describe('moving a row in Edit rows', () => {
  it('swaps it with its neighbour above or below', () => {
    expect(order(moveRow(ROWS, 'daily-jams', -1))).toEqual(['weekly-exploration', 'daily-jams', 'weekly-jams'])
    expect(order(moveRow(ROWS, 'weekly-exploration', 1))).toEqual(['weekly-jams', 'weekly-exploration', 'daily-jams'])
  })

  it('leaves the order as it is past either end', () => {
    expect(order(moveRow(ROWS, 'weekly-exploration', -1))).toEqual(order(ROWS))
    expect(order(moveRow(ROWS, 'daily-jams', 1))).toEqual(order(ROWS))
  })
})

describe('hiding a row in Edit rows', () => {
  it('flips only that row, keeping the order', () => {
    const next = toggleHidden(ROWS, 'daily-jams')
    expect(next.map((row) => row.hidden)).toEqual([false, false, false])
    expect(toggleHidden(ROWS, 'weekly-jams').map((row) => row.hidden)).toEqual([false, true, true])
    expect(ROWS[2].hidden).toBe(true)
  })
})
