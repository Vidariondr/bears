import { useState } from 'react'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { deleteLeftoverFolders, type LeftoverFolder } from './api'
import { deleteQuestion, fileSize } from './leftoverText'

export const LEFTOVER_FOLDERS_ID = 'leftover-folders'

type Props = {
  folders: LeftoverFolder[]
  open: boolean
  onOpenChange: (open: boolean) => void
  /** Folders were deleted, or a Delete was refused: the list (and Recent edits) load again. */
  onChanged: () => void
}

/** The "Leftover folders" section: folders in the music folder with no audio left in them, what's
 * in each, and Delete for the ticked ones (one Library edit, undone from Recent edits). Shown only
 * when there are some. */
export function LeftoverFolders({ folders, open, onOpenChange, onChanged }: Props) {
  const [ticked, setTicked] = useState<Set<string>>(new Set())
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ text: string; error: boolean } | null>(null)

  if (folders.length === 0) return null
  const picked = folders.filter((f) => ticked.has(f.path))
  const allTicked = picked.length === folders.length

  function toggle(path: string) {
    setConfirming(false)
    setTicked((prev) => {
      const next = new Set(prev)
      if (next.has(path)) next.delete(path)
      else next.add(path)
      return next
    })
  }

  async function remove() {
    setBusy(true)
    try {
      const done = await deleteLeftoverFolders(picked.map((f) => f.path))
      setMessage({ text: `Deleted ${done.deleted} ${done.deleted === 1 ? 'folder' : 'folders'}. Undo it in Recent edits.`, error: false })
      setTicked(new Set())
    } catch (err) {
      setMessage({ text: errorDetail(err), error: true })
    } finally {
      setBusy(false)
      setConfirming(false)
      onChanged()
    }
  }

  return (
    <details
      id={LEFTOVER_FOLDERS_ID}
      open={open}
      onToggle={(e) => onOpenChange(e.currentTarget.open)}
      className="rounded border border-line bg-raised text-sm"
    >
      <summary className="cursor-pointer px-3 py-2 font-semibold">Leftover folders ({folders.length})</summary>
      <div className="space-y-2 border-t border-line px-3 py-2">
        <p className="text-xs text-muted">
          Folders with no audio left in them, only files left behind (a cover from an album whose tracks have moved). Navidrome
          ignores them.
        </p>
        {message && (
          <p role="status" className={`text-xs ${message.error ? 'text-danger' : 'text-success'}`}>
            {message.text}
          </p>
        )}
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex cursor-pointer items-center gap-2 text-xs">
            <input
              type="checkbox"
              checked={allTicked}
              onChange={() => {
                setConfirming(false)
                setTicked(allTicked ? new Set() : new Set(folders.map((f) => f.path)))
              }}
              className="accent-accent"
            />
            Select all
          </label>
          <button
            type="button"
            disabled={busy || picked.length === 0}
            onClick={() => setConfirming(true)}
            className={BUTTON_SECONDARY}
          >
            Delete…
          </button>
        </div>
        {confirming && (
          <div role="alert" className="space-y-2 rounded border border-warning/60 bg-warning/10 p-2">
            <p>{deleteQuestion(picked)}</p>
            <p className="text-xs text-muted">Everything in them goes. Undo in Recent edits puts it back.</p>
            <div className="flex gap-2">
              <button type="button" disabled={busy} onClick={remove} className={BUTTON_PRIMARY}>
                {busy ? 'Deleting…' : 'Delete'}
              </button>
              <button type="button" onClick={() => setConfirming(false)} className={BUTTON_SECONDARY}>
                Keep them
              </button>
            </div>
          </div>
        )}
        <ul aria-label="Leftover folders" className="divide-y divide-line rounded border border-line">
          {folders.map((f) => (
            <li key={f.path} className="px-2 py-1.5">
              <label className="flex cursor-pointer items-start gap-2">
                <input
                  type="checkbox"
                  checked={ticked.has(f.path)}
                  onChange={() => toggle(f.path)}
                  className="mt-0.5 accent-accent"
                />
                <span className="min-w-0">
                  <span className="block break-all">{f.path}</span>
                  <span className="block text-xs break-all text-muted">
                    {[
                      ...f.files.map((x) => `${x.name} · ${fileSize(x.size)}`),
                      ...f.empty_folders.map((d) => `${d}/ · empty folder`),
                    ].join(', ') || 'empty folder'}
                  </span>
                </span>
              </label>
            </li>
          ))}
        </ul>
      </div>
    </details>
  )
}
