import type { RowSetting } from './api'

/** The rows with `series` moved one place up (-1) or down (1); unchanged past either end. */
export function moveRow(rows: RowSetting[], series: string, step: -1 | 1): RowSetting[] {
  const from = rows.findIndex((row) => row.series === series)
  const to = from + step
  if (from < 0 || to < 0 || to >= rows.length) return rows
  const next = [...rows]
  ;[next[from], next[to]] = [next[to], next[from]]
  return next
}

/** The rows with `series` hidden if it was shown, shown if it was hidden. */
export function toggleHidden(rows: RowSetting[], series: string): RowSetting[] {
  return rows.map((row) => (row.series === series ? { ...row, hidden: !row.hidden } : row))
}
