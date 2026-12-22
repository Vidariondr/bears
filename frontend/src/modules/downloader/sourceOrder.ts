import type { Source } from './api'

/** The orders of the Download sources the Settings page offers (at least one source). */
export const SOURCE_ORDERS: { label: string; order: Source[] }[] = [
  { label: 'Soulseek, then YouTube', order: ['soulseek', 'youtube'] },
  { label: 'YouTube, then Soulseek', order: ['youtube', 'soulseek'] },
  { label: 'Soulseek only', order: ['soulseek'] },
  { label: 'YouTube only', order: ['youtube'] },
]

/** An order as a `<select>` value. */
export function sourceOrderValue(order: Source[]): string {
  return order.join(',')
}
