import { useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import {
  chooseCover,
  clearChosenCover,
  folderCoverUrl,
  pendingCoverUrl,
  type CoverPick,
  type PendingImport,
} from './api'
import { CoverArt } from './CoverArt'
import { coverSourceLabel } from './CoverPreview'
import { CoverUploadOrLink } from './CoverUploadOrLink'
import { DIALOG_CLASS, useBackdropClose } from './dialog'
import { errorDetail } from './ReviewPanel'
import { BUTTON_SECONDARY } from './tagFields'

type Props = {
  track: PendingImport
  /** The selected Candidate, whose album's Folder cover gets a tile. */
  candidateIndex: number
  /** A pick or "Use default" changed the Chosen cover; the page swaps in the updated track. */
  onTrackUpdated: (track: PendingImport) => void
}

type Tile = {
  key: string
  /** Where the cover comes from, e.g. "Embedded" or "From iTunes". */
  label: string
  /** A second line, e.g. the album a Candidate's cover belongs to. */
  detail?: string | null
  /** Null for an empty tile (no such cover), which can't be picked. */
  url: string | null
  pick: CoverPick | null
  /** Says why an empty tile is empty. */
  emptyText?: string
}

function tilesFor(track: PendingImport, candidateIndex: number): Tile[] {
  const selected = track.candidates[candidateIndex]
  const tiles: Tile[] = [
    {
      key: 'embedded',
      label: 'Embedded',
      url: track.has_embedded_cover ? pendingCoverUrl(track.id) : null,
      pick: track.has_embedded_cover ? { kind: 'embedded' } : null,
      emptyText: 'None in this file',
    },
    {
      key: 'folder',
      label: 'Folder cover',
      url: selected?.folder_cover ? folderCoverUrl(track.id, candidateIndex) : null,
      pick: selected?.folder_cover ? { kind: 'folder', candidate_index: candidateIndex } : null,
      emptyText: selected?.fits_existing_album ? 'None in this album' : 'New album',
    },
  ]
  // A search can bring back the same cover more than once; one tile each.
  const seen = new Set<string>()
  track.candidates.forEach((candidate, i) => {
    if (!candidate.cover_url || seen.has(candidate.cover_url)) return
    seen.add(candidate.cover_url)
    tiles.push({
      key: `candidate-${i}`,
      label: coverSourceLabel(candidate.source),
      detail: candidate.album,
      url: candidate.cover_url,
      pick: { kind: 'candidate', candidate_index: i },
    })
  })
  return tiles
}

/**
 * "Change cover" button and its modal: one tile per cover the user can pick (the file's Embedded
 * cover, the album's Folder cover, every Candidate's cover) plus "Use default", then an upload
 * drop zone and an image link box. Picking one makes
 * it the Chosen cover; the server downloads and checks it there and then, so a bad image fails
 * here rather than at Accept.
 */
export function ChangeCover({ track, candidateIndex, onTrackUpdated }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const backdropClose = useBackdropClose()
  const [busyKey, setBusyKey] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function run(key: string, action: () => Promise<PendingImport>) {
    setBusyKey(key)
    setError(null)
    try {
      onTrackUpdated(await action())
      dialogRef.current?.close()
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setBusyKey(null)
    }
  }

  function show() {
    setError(null)
    dialogRef.current?.showModal()
  }

  const tiles = tilesFor(track, candidateIndex)
  const busy = busyKey !== null
  return (
    <>
      <button type="button" aria-haspopup="dialog" onClick={show} className={BUTTON_SECONDARY}>
        Change cover
      </button>
      {createPortal(
        <dialog ref={dialogRef} aria-labelledby="change-cover-title" {...backdropClose} className={DIALOG_CLASS}>
          <div className="space-y-3 p-4">
            <div className="flex items-center justify-between gap-2">
              <h2 id="change-cover-title" className="font-semibold">
                Change cover
              </h2>
              <button type="button" onClick={() => dialogRef.current?.close()} className={BUTTON_SECONDARY}>
                Close
              </button>
            </div>
            {error && (
              <p role="alert" className="text-sm text-danger">
                {error}
              </p>
            )}
            <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {tiles.map((tile) => (
                <li key={tile.key}>
                  <CoverTile
                    tile={tile}
                    busy={busyKey === tile.key}
                    disabled={busy}
                    onPick={(pick) => run(tile.key, () => chooseCover(track.id, pick))}
                  />
                </li>
              ))}
              <li>
                <button
                  type="button"
                  disabled={busy}
                  aria-pressed={!track.chosen_cover}
                  onClick={() => run('default', () => clearChosenCover(track.id))}
                  className={`${TILE} items-center justify-center text-center`}
                >
                  <span className="text-sm font-semibold">{busyKey === 'default' ? 'Resetting…' : 'Use default'}</span>
                  <span className="text-xs text-muted">Keep the current cover, or fill in a missing one</span>
                </button>
              </li>
            </ul>
            <CoverUploadOrLink trackId={track.id} busyKey={busyKey} disabled={busy} run={run} />
          </div>
        </dialog>,
        document.body,
      )}
    </>
  )
}

const TILE =
  'flex h-full w-full flex-col gap-1 rounded border border-line p-2 text-left hover:bg-fg/5 disabled:opacity-50 disabled:hover:bg-transparent aria-pressed:border-accent aria-pressed:ring-1 aria-pressed:ring-accent'

/** One pickable cover: the image, where it comes from, and its resolution once loaded. */
function CoverTile({
  tile,
  busy,
  disabled,
  onPick,
}: {
  tile: Tile
  busy: boolean
  disabled: boolean
  onPick: (pick: CoverPick) => void
}) {
  const [measured, setMeasured] = useState<{ url: string; size: string } | null>(null)
  const resolution = measured && measured.url === tile.url ? measured.size : null
  const pick = tile.pick
  return (
    <button
      type="button"
      disabled={disabled || pick === null}
      onClick={() => pick && onPick(pick)}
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
