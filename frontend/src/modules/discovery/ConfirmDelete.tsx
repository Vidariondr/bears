import { useEffect, useRef, useState } from 'react'
import { BUTTON_SECONDARY } from '../../shared/controls'
import { DIALOG_CLASS, useBackdropClose } from '../../shared/dialog'
import { errorDetail } from '../../shared/errorDetail'

const BUTTON_DELETE =
  'rounded border border-danger/60 bg-raised px-2 py-1 text-xs font-semibold text-danger hover:bg-danger/10 disabled:opacity-50'

/**
 * The confirm before a delete that can't be undone: a native <dialog> (Esc or the backdrop
 * cancels) with the question, "Delete" and "Cancel". Open while `question` is set; a failed
 * `onDelete` keeps it open with the error.
 */
export function ConfirmDelete({
  question,
  onDelete,
  onCancel,
}: {
  question: string | null
  onDelete: () => Promise<void>
  onCancel: () => void
}) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const backdropClose = useBackdropClose(onCancel)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const dialog = dialogRef.current
    if (dialog === null) return
    if (question !== null && !dialog.open) {
      setError(null)
      dialog.showModal()
    } else if (question === null && dialog.open) {
      dialog.close()
    }
  }, [question])

  async function handleDelete() {
    setBusy(true)
    setError(null)
    try {
      await onDelete()
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="confirm-delete-question"
      {...backdropClose}
      onCancel={(e) => {
        e.preventDefault()
        onCancel()
      }}
      className={`${DIALOG_CLASS} max-w-sm`}
    >
      <div className="space-y-3 p-4">
        <p id="confirm-delete-question" className="text-sm break-words">
          {question}
        </p>
        {error && (
          <p role="alert" className="text-sm text-danger">
            Couldn't delete: {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <button type="button" className={BUTTON_SECONDARY} onClick={onCancel}>
            Cancel
          </button>
          <button type="button" className={BUTTON_DELETE} disabled={busy} onClick={() => void handleDelete()}>
            Delete
          </button>
        </div>
      </div>
    </dialog>
  )
}
