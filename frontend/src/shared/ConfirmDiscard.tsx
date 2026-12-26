import { useEffect, useId, useRef } from 'react'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from './controls'
import { DIALOG_CLASS, useBackdropClose } from './dialog'

/**
 * "Discard your changes?" as a centred modal over the dimmed page, with "Keep editing" and
 * "Discard". Open while `consequence` (one line on what discarding loses) is set. Focus starts on
 * Keep editing, the safe choice, and the browser returns it where it was on close; Esc and a
 * click on the backdrop mean Keep editing.
 */
export function ConfirmDiscard({
  consequence,
  onDiscard,
  onKeepEditing,
}: {
  consequence: string | null
  onDiscard: () => void
  onKeepEditing: () => void
}) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const keepRef = useRef<HTMLButtonElement>(null)
  const backdropClose = useBackdropClose(onKeepEditing)
  const id = useId()

  useEffect(() => {
    const dialog = dialogRef.current
    if (dialog === null) return
    if (consequence !== null && !dialog.open) {
      dialog.showModal()
      keepRef.current?.focus()
    } else if (consequence === null && dialog.open) {
      dialog.close()
    }
  }, [consequence])

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={`${id}-question`}
      aria-describedby={`${id}-consequence`}
      {...backdropClose}
      onCancel={(e) => {
        e.preventDefault()
        onKeepEditing()
      }}
      className={`${DIALOG_CLASS} max-w-sm`}
    >
      <div className="space-y-3 p-4">
        <h2 id={`${id}-question`} className="text-base font-semibold text-fg">
          Discard your changes?
        </h2>
        <p id={`${id}-consequence`} className="text-sm break-words text-muted">
          {consequence}
        </p>
        <div className="flex flex-wrap justify-end gap-2">
          <button ref={keepRef} type="button" className={`${BUTTON_SECONDARY} px-3 py-1.5 text-sm`} onClick={onKeepEditing}>
            Keep editing
          </button>
          <button type="button" className={`${BUTTON_PRIMARY} px-3 py-1.5 text-sm`} onClick={onDiscard}>
            Discard
          </button>
        </div>
      </div>
    </dialog>
  )
}
