import { type PointerEvent, type MouseEvent, useRef } from 'react'

/** The look of the app's modals: a native <dialog> (Esc closes it, focus is trapped and
 * restored by the browser) on a blurred backdrop. */
export const DIALOG_CLASS =
  'm-auto max-h-[85vh] w-[min(40rem,calc(100vw-2rem))] rounded border border-line bg-raised p-0 text-fg shadow-lg backdrop:bg-surface/80 backdrop:backdrop-blur-sm'

/** True when the pointer is outside the dialog's box, i.e. on its backdrop. */
function isOutside(dialog: HTMLElement, e: { clientX: number; clientY: number }): boolean {
  const r = dialog.getBoundingClientRect()
  return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom
}

/**
 * Handlers that close a <dialog> on a click on its backdrop. Only when the press and the release
 * both land outside the dialog box: checking `e.target` alone would also close on a click on the
 * dialog's scrollbar, or on a text selection dragged out onto the backdrop. With `onClose`, that
 * click calls it instead of closing (e.g. to ask first about unsaved changes).
 */
export function useBackdropClose(onClose?: () => void) {
  const pressedOutside = useRef(false)
  return {
    onPointerDown: (e: PointerEvent<HTMLDialogElement>) => {
      pressedOutside.current = isOutside(e.currentTarget, e)
    },
    onClick: (e: MouseEvent<HTMLDialogElement>) => {
      if (pressedOutside.current && isOutside(e.currentTarget, e)) {
        if (onClose) onClose()
        else e.currentTarget.close()
      }
      pressedOutside.current = false
    },
  }
}
