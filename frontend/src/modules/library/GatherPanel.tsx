import { useEffect, useState } from 'react'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import {
  previewGather,
  runGather,
  undoEdit,
  type GatherMove,
  type GatherPreview,
  type GatherResult,
  type LeftBehind,
} from './api'
import { gatherHeadline } from './gatherText'

type Props = {
  albumId: number
  /** Gather (or its Undo) moved files: reload the album. */
  onMoved: () => void
  onClose: () => void
}

/** "Gather into one folder" on a Scattered album: the preview of every move, then the result
 * with what stayed behind and Undo. */
export function GatherPanel({ albumId, onMoved, onClose }: Props) {
  const [preview, setPreview] = useState<GatherPreview | null>(null)
  const [result, setResult] = useState<GatherResult | null>(null)
  const [undone, setUndone] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    previewGather(albumId)
      .then((loaded) => {
        if (live) setPreview(loaded)
      })
      .catch((err) => {
        if (live) setError(errorDetail(err))
      })
    return () => {
      live = false
    }
  }, [albumId])

  async function act(run: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await run()
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setBusy(false)
    }
  }

  const gather = () =>
    act(async () => {
      setResult(await runGather(albumId))
      onMoved()
    })
  const undo = (entryId: number) =>
    act(async () => {
      await undoEdit(entryId)
      setUndone(true)
      onMoved()
    })

  return (
    <section aria-label="Gather into one folder" className="space-y-2 rounded border border-line bg-raised p-2 text-sm text-fg">
      {error && <p className="text-danger">{error}</p>}
      {!preview && !error && <p className="text-muted">Working out the moves…</p>}
      {result ? (
        <div className="space-y-2">
          <p>{undone ? 'Undone: every file is back where it was.' : `Gathered ${result.moved === 1 ? '1 track' : `${result.moved} tracks`} into one folder.`}</p>
          {!undone && <LeftBehindList left={result.left_behind} title="Left behind" />}
          <div className="flex gap-2">
            {!undone && (
              <button type="button" className={BUTTON_SECONDARY} disabled={busy} onClick={() => undo(result.entry_id)}>
                Undo
              </button>
            )}
            <button type="button" className={BUTTON_SECONDARY} onClick={onClose}>
              Close
            </button>
          </div>
        </div>
      ) : (
        preview && (
          <div className="space-y-2">
            {preview.into && (
              <p className="font-semibold break-all">
                {gatherHeadline(preview.tracks.length, preview.folder_count, preview.into)}
              </p>
            )}
            {preview.blocked.map((reason) => (
              <p key={reason} className="text-warning">
                {reason}
              </p>
            ))}
            <MoveList moves={preview.tracks} />
            {preview.files.length > 0 && (
              <>
                <p className="text-muted">Moving along:</p>
                <MoveList moves={preview.files} />
              </>
            )}
            <LeftBehindList left={preview.left_behind} title="Staying behind" />
            <div className="flex gap-2">
              <button
                type="button"
                className={BUTTON_PRIMARY}
                disabled={busy || preview.blocked.length > 0 || preview.tracks.length === 0}
                onClick={gather}
              >
                Gather
              </button>
              <button type="button" className={BUTTON_SECONDARY} disabled={busy} onClick={onClose}>
                Cancel
              </button>
            </div>
          </div>
        )
      )}
    </section>
  )
}

function MoveList({ moves }: { moves: GatherMove[] }) {
  return (
    <ul className="space-y-0.5 text-xs break-all">
      {moves.map((move) => (
        <li key={move.from}>
          <span className="text-muted">{move.from}</span> → <span>{move.to}</span>
          {move.clash && <span className="text-danger"> (another file is already there)</span>}
        </li>
      ))}
    </ul>
  )
}

function LeftBehindList({ left, title }: { left: LeftBehind[]; title: string }) {
  if (left.length === 0) return null
  return (
    <div className="text-xs">
      <p className="text-muted">{title} (Bears never deletes these):</p>
      <ul className="ml-4 list-disc break-all">
        {left.map((folder) => (
          <li key={folder.folder}>
            {folder.folder}: {folder.files.join(', ')}
          </li>
        ))}
      </ul>
    </div>
  )
}
