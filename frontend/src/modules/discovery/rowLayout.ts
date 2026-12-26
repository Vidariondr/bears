import type { RowSetting } from './api'

/** The rows with `series` moved to `index` (the others close up behind it); the same array when
 * it's already there or `index` is past either end. */
export function moveRowTo(rows: RowSetting[], series: string, index: number): RowSetting[] {
  const from = rows.findIndex((row) => row.series === series)
  if (from < 0 || from === index || index < 0 || index >= rows.length) return rows
  const next = rows.filter((row) => row.series !== series)
  next.splice(index, 0, rows[from])
  return next
}

/** Where a row dragged from `from` drops when its centre is at `y`: one place for each other
 * row whose centre (`centres`, in list order, measured when the drag began) it is below. */
export function dropIndex(centres: number[], from: number, y: number): number {
  return centres.filter((centre, index) => index !== from && centre < y).length
}

/** The rows with `series` hidden if it was shown, shown if it was hidden. */
export function toggleHidden(rows: RowSetting[], series: string): RowSetting[] {
  return rows.map((row) => (row.series === series ? { ...row, hidden: !row.hidden } : row))
}
