import { describe, expect, it } from 'vitest'
import type { RowSetting } from './api'
import { dropIndex, moveRowTo, toggleHidden } from './rowLayout'

const ROWS: RowSetting[] = [
  { series: 'weekly-exploration', name: 'Weekly Exploration', hidden: false },
  { series: 'weekly-jams', name: 'Weekly Jams', hidden: false },
  { series: 'daily-jams', name: 'Daily Jams', hidden: true },
]

const order = (rows: RowSetting[]) => rows.map((row) => row.series)

describe('moving a row in Edit rows', () => {
  it('moves it to the top', () => {
    expect(order(moveRowTo(ROWS, 'daily-jams', 0))).toEqual(['daily-jams', 'weekly-exploration', 'weekly-jams'])
  })

  it('moves it to the end', () => {
    expect(order(moveRowTo(ROWS, 'weekly-exploration', 2))).toEqual(['weekly-jams', 'daily-jams', 'weekly-exploration'])
  })

  it('moves it one place, keeping its hidden mark', () => {
    const next = moveRowTo(ROWS, 'daily-jams', 1)
    expect(order(next)).toEqual(['weekly-exploration', 'daily-jams', 'weekly-jams'])
    expect(next[1].hidden).toBe(true)
  })

  it('leaves the order as it is at its own index or past either end', () => {
    expect(moveRowTo(ROWS, 'weekly-jams', 1)).toBe(ROWS)
    expect(moveRowTo(ROWS, 'weekly-jams', -1)).toBe(ROWS)
    expect(moveRowTo(ROWS, 'weekly-jams', 3)).toBe(ROWS)
  })
})

describe('where a dragged row drops', () => {
  // Rows 40px tall with 8px between them: centres at 20, 68, 116.
  const CENTRES = [20, 68, 116]

  it('lands above the first row once its centre passes the first centre', () => {
    expect(dropIndex(CENTRES, 1, 19)).toBe(0)
    expect(dropIndex(CENTRES, 1, -50)).toBe(0)
  })

  it('stays put until it passes a neighbour', () => {
    expect(dropIndex(CENTRES, 1, 21)).toBe(1)
    expect(dropIndex(CENTRES, 1, 115)).toBe(1)
  })

  it('lands at the end once it passes the last centre', () => {
    expect(dropIndex(CENTRES, 0, 117)).toBe(2)
    expect(dropIndex(CENTRES, 0, 500)).toBe(2)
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
