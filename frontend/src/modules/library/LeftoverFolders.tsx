import { useState } from 'react'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { bringBackLeftoverFolder, deleteLeftoverFolders, dismissLeftoverFolders, type LeftoverFolder } from './api'
import { deleteQuestion, dismissedText, fileSize } from './leftoverText'

export const LEFTOVER_FOLDERS_ID = 'leftover-folders'

type Props = {
  folders: LeftoverFolder[]
  /** The Dismissed folders (relative to the music folder): off the list until brought back. */
  dismissed: string[]
  open: boolean
  onOpenChange: (open: boolean) => void
  /** Folders were deleted, or a Delete was refused: the list (and Recent edits) load again. */
  onChanged: () => void
  /** Folders were dismissed or brought back (no Library edit): the list loads again. */
  onListChanged: () => void
}

/** The "Leftover folders" section: folders in the music folder with no audio left in them, what's
 * in each, and Delete for the ticked ones (one Library edit, undone from Recent edits). Dismiss
 * takes a folder off the list for good (no files change), and the Dismissed folders line at the
 * end brings one back. Shown while there are Leftover folders or Dismissed folders. */
export function LeftoverFolders({ folders, dismissed, open, onOpenChange, onChanged, onListChanged }: Props) {
  const [ticked, setTicked] = useState<Set<string>>(new Set())
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ text: string; error: boolean } | null>(null)
  const [showDismissed, setShowDismissed] = useState(false)

  if (folders.length === 0 && dismissed.length === 0) return null
  const picked = folders.filter((f) => ticked.has(f.path))
  const allTicked = folders.length > 0 && picked.length === folders.length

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

  /** Dismiss or Bring back: no Library edit, so only the list loads again afterwards. */
  async function changeList(change: () => Promise<void>) {
    setBusy(true)
    try {
      await change()
    } catch (err) {
      setMessage({ text: errorDetail(err), error: true })
    } finally {
      setBusy(false)
      onListChanged()
    }
  }

  function dismiss(paths: string[]) {
    setConfirming(false)
    return changeList(async () => {
      await dismissLeftoverFolders(paths)
      setMessage({ text: dismissedText(paths.length), error: false })
      setTicked((prev) => new Set([...prev].filter((p) => !paths.includes(p))))
    })
  }

  function bringBack(path: string) {
    return changeList(async () => {
      await bringBackLeftoverFolder(path)
      setMessage(null)
    })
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
          ignores them. Dismiss a folder you want to keep: it leaves the list and is never deleted.
        </p>
        {message && (
          <p role="status" className={`text-xs ${message.error ? 'text-danger' : 'text-success'}`}>
            {message.text}
          </p>
        )}
        {folders.length > 0 && (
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
            <button
              type="button"
              disabled={busy || picked.length === 0}
              onClick={() => dismiss(picked.map((f) => f.path))}
              className={BUTTON_SECONDARY}
            >
              Dismiss
            </button>
          </div>
        )}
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
        {folders.length > 0 && (
          <ul aria-label="Leftover folders" className="divide-y divide-line rounded border border-line">
            {folders.map((f) => (
              <li key={f.path} className="flex items-start gap-2 px-2 py-1.5">
                <label className="flex min-w-0 flex-1 cursor-pointer items-start gap-2">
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
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => dismiss([f.path])}
                  aria-label={`Dismiss ${f.path}`}
                  className={`${BUTTON_SECONDARY} shrink-0`}
                >
                  Dismiss
                </button>
              </li>
            ))}
          </ul>
        )}
        {dismissed.length > 0 && (
          <div>
            <button
              type="button"
              aria-expanded={showDismissed}
              onClick={() => setShowDismissed((s) => !s)}
              className="text-xs text-muted hover:text-fg"
            >
              Dismissed folders ({dismissed.length})
            </button>
            {showDismissed && (
              <ul aria-label="Dismissed folders" className="mt-1 divide-y divide-line rounded border border-line">
                {dismissed.map((path) => (
                  <li key={path} className="flex items-start gap-2 px-2 py-1.5 text-muted">
                    <span className="min-w-0 flex-1 break-all">{path}</span>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => bringBack(path)}
                      aria-label={`Bring back ${path}`}
                      className={`${BUTTON_SECONDARY} shrink-0`}
                    >
                      Bring back
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </details>
  )
}
