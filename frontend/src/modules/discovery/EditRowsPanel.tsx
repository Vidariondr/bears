import { useLayoutEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { editRows, type HomeRows, type RowSetting } from './api'
import { dropIndex, moveRowTo, toggleHidden } from './rowLayout'

/** A row picked up by its grip: dragged by a pointer (`pointerId`, a mouse or a finger) or moved
 * from the keyboard (`pointerId` null). The list keeps its order until the drop: the row is drawn
 * `dy` from its place and the rows it has passed slide by `step` (both measured at pick-up) to
 * make room, so no element moves in the page and the grip keeps its focus. */
type Lift = { series: string; pointerId: number | null; from: number; to: number; startY: number; dy: number; centres: number[]; step: number }

/** Edit rows: drag each series by its grip (mouse, touch, or keyboard: Space/Enter picks it up,
 * ↑/↓ move it, Space/Enter drops it, Esc puts it back) and hide or show it. Each drop and each
 * Hide/Show is saved in Bears right away (so it holds on any browser); showing a hidden series
 * starts a check. */
export function EditRowsPanel({
  layout,
  onSaved,
  onDone,
}: {
  layout: RowSetting[]
  onSaved: (home: HomeRows) => void
  onDone: () => void
}) {
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  /** The dropped order, shown while it's being saved. */
  const [preview, setPreview] = useState<RowSetting[] | null>(null)
  const [lift, setLift] = useState<Lift | null>(null)
  const [said, setSaid] = useState('')
  /** A grip to focus again after a keyboard drop moved its row. */
  const [refocus, setRefocus] = useState<string | null>(null)
  const list = useRef<HTMLUListElement>(null)
  const grips = useRef(new Map<string, HTMLButtonElement>())

  const rows = preview ?? layout
  const place = (index: number) => `position ${index + 1} of ${rows.length}`

  useLayoutEffect(() => {
    if (refocus === null) return
    grips.current.get(refocus)?.focus()
    setRefocus(null)
  }, [refocus])

  async function save(next: RowSetting[]) {
    setSaving(true)
    setError(null)
    try {
      onSaved(await editRows(next))
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setSaving(false)
      setPreview(null)
    }
  }

  function pickUp(row: RowSetting, from: number, pointerId: number | null, startY: number): Lift | null {
    if (list.current === null) return null
    const rects = [...list.current.children].map((item) => item.getBoundingClientRect())
    const step = rects.length > 1 ? rects[1].top - rects[0].top : rects[0].height
    const centres = rects.map((rect) => rect.top + rect.height / 2)
    return { series: row.series, pointerId, from, to: from, startY, dy: 0, centres, step }
  }

  function drop(row: RowSetting, picked: Lift) {
    setLift(null)
    const next = moveRowTo(layout, row.series, picked.to)
    if (next === layout) {
      setSaid(`${row.name} dropped, still at ${place(picked.to)}`)
      return
    }
    setSaid(`${row.name} moved to ${place(picked.to)}`)
    setPreview(next)
    void save(next)
  }

  function putBack(row: RowSetting, picked: Lift) {
    setLift(null)
    setSaid(`${row.name} put back at ${place(picked.from)}`)
  }

  function onPointerDown(event: PointerEvent<HTMLButtonElement>, row: RowSetting, from: number) {
    if (saving || lift !== null || event.button !== 0) return
    event.preventDefault()
    event.currentTarget.setPointerCapture(event.pointerId)
    setLift(pickUp(row, from, event.pointerId, event.clientY))
  }

  function onPointerMove(event: PointerEvent<HTMLButtonElement>) {
    if (lift === null || event.pointerId !== lift.pointerId) return
    const dy = event.clientY - lift.startY
    setLift({ ...lift, dy, to: dropIndex(lift.centres, lift.from, lift.centres[lift.from] + dy) })
  }

  function onPointerEnd(event: PointerEvent<HTMLButtonElement>, row: RowSetting, cancelled: boolean) {
    if (lift === null || event.pointerId !== lift.pointerId) return
    if (cancelled) putBack(row, lift)
    else drop(row, lift)
  }

  function onKeyDown(event: KeyboardEvent<HTMLButtonElement>, row: RowSetting, index: number) {
    const pick = event.key === ' ' || event.key === 'Enter'
    if (lift === null) {
      if (!pick || saving) return
      event.preventDefault()
      const picked = pickUp(row, index, null, 0)
      setLift(picked)
      if (picked !== null) {
        setSaid(`${row.name} picked up at ${place(index)}. Press ↑ or ↓ to move it, Space to drop it, Esc to put it back.`)
      }
      return
    }
    if (lift.pointerId !== null) return
    if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
      event.preventDefault()
      const to = lift.to + (event.key === 'ArrowUp' ? -1 : 1)
      if (to < 0 || to >= rows.length) return
      setLift({ ...lift, to, dy: (to - lift.from) * lift.step })
      setSaid(`${row.name}, ${place(to)}`)
    } else if (pick) {
      event.preventDefault()
      drop(row, lift)
      setRefocus(row.series)
    } else if (event.key === 'Escape') {
      event.preventDefault()
      putBack(row, lift)
    }
  }

  /** How far the row at `index` is drawn from its place while a row is picked up. */
  function offset(index: number): number {
    if (lift === null) return 0
    if (index === lift.from) return lift.dy
    if (lift.from < index && index <= lift.to) return -lift.step
    if (lift.to <= index && index < lift.from) return lift.step
    return 0
  }

  return (
    <div role="group" aria-label="Edit rows" className="mb-4 rounded border border-line bg-raised p-3">
      <p className="mb-2 text-xs font-semibold tracking-wide text-muted uppercase">Rows</p>
      <ul ref={list} className="flex flex-col gap-2">
        {rows.map((row, index) => {
          const lifted = lift?.series === row.series
          // The pointer's row follows it exactly; every other move slides.
          const slides = lift !== null && !(lifted && lift.pointerId !== null)
          return (
            <li
              key={row.series}
              style={lift === null ? undefined : { transform: `translateY(${offset(index)}px)` }}
              className={`flex items-center gap-2 rounded bg-raised text-sm ${slides ? 'transition-transform' : ''} ${
                lifted ? 'relative z-10 shadow-lg ring-2 ring-accent' : ''
              }`}
            >
              <button
                type="button"
                ref={(grip) => {
                  if (grip === null) grips.current.delete(row.series)
                  else grips.current.set(row.series, grip)
                }}
                className={`${BUTTON_SECONDARY} touch-none select-none ${lifted ? 'cursor-grabbing' : 'cursor-grab'}`}
                aria-label={`Reorder ${row.name}`}
                aria-pressed={lifted && lift.pointerId === null}
                onPointerDown={(event) => onPointerDown(event, row, index)}
                onPointerMove={onPointerMove}
                onPointerUp={(event) => onPointerEnd(event, row, false)}
                onPointerCancel={(event) => onPointerEnd(event, row, true)}
                onKeyDown={(event) => onKeyDown(event, row, index)}
                onBlur={() => {
                  if (lifted && lift.pointerId === null) putBack(row, lift)
                }}
              >
                <span aria-hidden="true">⠿</span>
              </button>
              <span className={`min-w-0 flex-1 truncate ${row.hidden ? 'text-muted line-through' : ''}`}>{row.name}</span>
              <button
                type="button"
                className={BUTTON_SECONDARY}
                aria-label={`${row.hidden ? 'Show' : 'Hide'} ${row.name}`}
                disabled={saving || lift !== null}
                onClick={() => void save(toggleHidden(layout, row.series))}
              >
                {row.hidden ? 'Show' : 'Hide'}
              </button>
            </li>
          )
        })}
      </ul>
      <p role="status" className="sr-only">
        {said}
      </p>
      {error !== null && (
        <p role="alert" className="mt-2 text-sm text-danger">
          Couldn't save the rows: {error}
        </p>
      )}
      <div className="mt-3 flex justify-end">
        <button type="button" className={BUTTON_PRIMARY} onClick={onDone}>
          Done
        </button>
      </div>
    </div>
  )
}
