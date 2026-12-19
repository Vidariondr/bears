import { useState } from 'react'
import { CoverArt } from './CoverArt'

/** One cover in a Change cover modal. `P` is what picking it hands back (the module's pick). */
export type Tile<P> = {
  key: string
  /** Where the cover comes from, e.g. "Embedded" or "From iTunes". */
  label: string
  /** A second line, e.g. the album a Candidate's cover belongs to. */
  detail?: string | null
  /** Null for an empty tile (no such cover), which can't be picked. */
  url: string | null
  pick: P | null
  /** Says why an empty tile is empty. */
  emptyText?: string
  /** This cover is the one in use (e.g. the Chosen cover). */
  chosen?: boolean
}

export const TILE =
  'flex h-full w-full flex-col gap-1 rounded border border-line p-2 text-left hover:bg-fg/5 disabled:opacity-50 disabled:hover:bg-transparent aria-pressed:border-accent aria-pressed:ring-1 aria-pressed:ring-accent'

/** One pickable cover: the image, where it comes from, and its resolution once loaded. */
export function CoverTile<P>({
  tile,
  busy,
  disabled,
  onPick,
}: {
  tile: Tile<P>
  busy: boolean
  disabled: boolean
  onPick: (pick: P) => void
}) {
  const [measured, setMeasured] = useState<{ url: string; size: string } | null>(null)
  const resolution = measured && measured.url === tile.url ? measured.size : null
  const pick = tile.pick
  return (
    <button
      type="button"
      disabled={disabled || pick === null}
      onClick={() => pick !== null && onPick(pick)}
      aria-pressed={tile.chosen ?? false}
      data-cover-tile={tile.key}
      className={TILE}
    >
      <CoverArt
        url={tile.url}
        size="lg"
        onLoad={(width, height) => tile.url && setMeasured({ url: tile.url, size: `${width}×${height}` })}
      />
      <span className="truncate text-sm font-semibold">{tile.label}</span>
      {tile.detail && <span className="truncate text-xs text-muted">{tile.detail}</span>}
      <span className="text-xs text-muted">
        {busy ? 'Checking…' : tile.url ? (resolution ?? '…') : tile.emptyText}
      </span>
    </button>
  )
}
