import { useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { BUTTON_SECONDARY } from './controls'
import type { CoverSearchAnswer, LinkPick } from './covers'
import { CoverSearch } from './CoverSearch'
import { CoverTile, type Tile } from './CoverTile'
import { CoverUploadOrLink } from './CoverUploadOrLink'
import { DIALOG_CLASS, useBackdropClose } from './dialog'
import { errorDetail } from './errorDetail'

/** Runs one pick through the modal: its tile shows busy, a failure shows in the error line, and
 * success closes the modal. */
export type RunPick = (key: string, action: () => Promise<void>) => void

type Props<P> = {
  /** Covers the user already has to pick from (e.g. the file's own), before the upload box. */
  tiles?: Tile<P>[]
  /** More tiles after those, e.g. "Use default"; they run their action through `run`. */
  extraTiles?: (run: RunPick, busyKey: string | null) => ReactNode
  /** A line under the title saying what picking a cover does. */
  note?: ReactNode
  /** The cover search's starting query. */
  searchQuery: string
  /** A change of it starts a fresh cover search (default: the query). */
  searchKey?: string
  search: (query: string) => Promise<CoverSearchAnswer>
  /** The link of the cover in use, so its search tile shows as chosen; null without one. */
  chosenUrl: string | null
  /** Use a tile's cover, a cover search result or a pasted link. Rejects with the user's message. */
  apply: (pick: P | LinkPick) => Promise<void>
  /** Use an uploaded image. Rejects with the user's message. */
  upload: (file: File) => Promise<void>
}

/**
 * "Change cover" button and its modal: the given tiles, an upload drop zone (or "Choose file…"),
 * an image link box, and a cover search whose results are tiles too. The server downloads and
 * checks a pick there and then, so a bad image fails here with its message.
 */
export function ChangeCover<P>({
  tiles = [],
  extraTiles,
  note,
  searchQuery,
  searchKey,
  search,
  chosenUrl,
  apply,
  upload,
}: Props<P>) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const backdropClose = useBackdropClose()
  const [busyKey, setBusyKey] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const run: RunPick = async (key, action) => {
    setBusyKey(key)
    setError(null)
    try {
      await action()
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

  const busy = busyKey !== null
  const extra = extraTiles?.(run, busyKey)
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
            {note && <p className="text-sm text-muted">{note}</p>}
            {error && (
              <p role="alert" className="text-sm text-danger">
                {error}
              </p>
            )}
            {(tiles.length > 0 || extra) && (
              <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {tiles.map((tile) => (
                  <li key={tile.key}>
                    <CoverTile
                      tile={tile}
                      busy={busyKey === tile.key}
                      disabled={busy}
                      onPick={(pick) => run(tile.key, () => apply(pick))}
                    />
                  </li>
                ))}
                {extra}
              </ul>
            )}
            <CoverUploadOrLink
              busyKey={busyKey}
              disabled={busy}
              onUpload={(file) => run('upload', () => upload(file))}
              onLink={(pick) => run('link', () => apply(pick))}
            />
            <CoverSearch
              key={searchKey ?? searchQuery}
              initialQuery={searchQuery}
              search={search}
              chosenUrl={chosenUrl}
              busyKey={busyKey}
              onPick={(key, pick) => run(key, () => apply(pick))}
            />
          </div>
        </dialog>,
        document.body,
      )}
    </>
  )
}
