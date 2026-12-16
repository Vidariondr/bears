import { useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import {
  chooseCover,
  clearChosenCover,
  folderCoverUrl,
  pendingCoverUrl,
  type PendingImport,
} from './api'
import { coverSourceLabel } from './CoverPreview'
import { CoverSearch } from './CoverSearch'
import { CoverTile, TILE, type Tile } from './CoverTile'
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

/** The cover search's starting query: the selected Candidate's album artist and album. */
function coverSearchQuery(track: PendingImport, candidateIndex: number): string {
  const selected = track.candidates[candidateIndex]
  return [selected?.album_artist ?? selected?.artist, selected?.album].filter(Boolean).join(' ')
}

/**
 * "Change cover" button and its modal: one tile per cover the user can pick (the file's Embedded
 * cover, the album's Folder cover, every Candidate's cover), "Use default", an upload drop zone
 * and an image link box, and a cover search whose results are tiles too. Picking one makes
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
            <CoverSearch
              key={`${track.id}:${coverSearchQuery(track, candidateIndex)}`}
              initialQuery={coverSearchQuery(track, candidateIndex)}
              busyKey={busyKey}
              onPick={(key, pick) => run(key, () => chooseCover(track.id, pick))}
            />
          </div>
        </dialog>,
        document.body,
      )}
    </>
  )
}
