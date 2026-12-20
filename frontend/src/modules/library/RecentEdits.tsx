import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../../shared/api'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { listEdits, previewUndo, undoEdit, type EditEntry, type EditPreview } from './api'
import { canUndo, editOutcome, hasPendingMove } from './editOutcome'

const PENDING_POLL_MS = 5000

type Props = {
  /** Bumped when an edit was saved elsewhere on the page. */
  version: number
  /** An Undo went through, or a Pending move finished: the table should reload. */
  onChanged: () => void
}

/** The "Recent edits" panel: the newest 50 Library edits, what became of each, and Undo
 * (refused, with the reason, when a file changed outside Bears since). */
export function RecentEdits({ version, onChanged }: Props) {
  const [entries, setEntries] = useState<EditEntry[] | null>(null)
  const [busyId, setBusyId] = useState<number | null>(null)
  const [confirming, setConfirming] = useState<{ id: number; preview: EditPreview } | null>(null)
  const [refusal, setRefusal] = useState<{ id: number; message: string } | null>(null)
  const pending = useRef(false)

  const load = useCallback(async () => {
    try {
      const loaded = await listEdits()
      setEntries(loaded)
      const now = hasPendingMove(loaded)
      if (pending.current && !now) onChanged()
      pending.current = now
    } catch {
      // The next load tries again; the page works without the history.
    }
  }, [onChanged])

  useEffect(() => {
    void load()
  }, [load, version])

  // While a Pending move waits, check now and then for it to land.
  const waiting = entries != null && hasPendingMove(entries)
  useEffect(() => {
    if (!waiting) return
    const interval = setInterval(load, PENDING_POLL_MS)
    return () => clearInterval(interval)
  }, [waiting, load])

  async function run(id: number, confirm: string | null) {
    setBusyId(id)
    setRefusal(null)
    try {
      await undoEdit(id, confirm)
      setConfirming(null)
      onChanged()
      await load()
    } catch (err) {
      setConfirming(null)
      if (err instanceof ApiError && err.code === 'confirmation_needed') {
        setConfirming({ id, preview: await previewUndo(id) })
      } else {
        setRefusal({ id, message: errorDetail(err) })
      }
    } finally {
      setBusyId(null)
    }
  }

  async function undo(id: number) {
    setBusyId(id)
    setRefusal(null)
    let shown: EditPreview
    try {
      shown = await previewUndo(id)
    } catch (err) {
      setRefusal({ id, message: errorDetail(err) })
      setBusyId(null)
      return
    }
    setBusyId(null)
    if (shown.blocked.length) setRefusal({ id, message: shown.blocked[0] })
    else if (shown.verdict === 'unchanged') await run(id, null)
    else setConfirming({ id, preview: shown })
  }

  if (entries === null || entries.length === 0) return null
  return (
    <details className="rounded border border-line bg-raised text-sm">
      <summary className="cursor-pointer px-3 py-2 font-semibold">Recent edits ({entries.length})</summary>
      <ul aria-label="Recent edits" className="divide-y divide-line border-t border-line">
        {entries.map((e) => (
          <li key={e.id} className="space-y-1 px-3 py-2">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="break-words">{e.label}</p>
                <p className="text-xs text-muted">
                  {new Date(e.created_at).toLocaleString()} · {editOutcome(e)}
                </p>
              </div>
              {canUndo(e) && (
                <button type="button" disabled={busyId !== null} onClick={() => undo(e.id)} className={BUTTON_SECONDARY}>
                  {busyId === e.id ? 'Undoing…' : 'Undo'}
                </button>
              )}
            </div>
            {refusal?.id === e.id && <p className="text-xs text-danger">{refusal.message}</p>}
            {confirming?.id === e.id && (
              <div role="alert" className="space-y-2 rounded border border-warning/60 bg-warning/10 p-2">
                {confirming.preview.messages.map((m) => (
                  <p key={m}>{m}</p>
                ))}
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={busyId !== null}
                    onClick={() => run(e.id, confirming.preview.confirm)}
                    className={BUTTON_PRIMARY}
                  >
                    Undo anyway
                  </button>
                  <button type="button" onClick={() => setConfirming(null)} className={BUTTON_SECONDARY}>
                    Keep it
                  </button>
                </div>
              </div>
            )}
          </li>
        ))}
      </ul>
    </details>
  )
}
