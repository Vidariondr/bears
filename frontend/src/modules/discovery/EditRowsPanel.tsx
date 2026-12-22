import { useState } from 'react'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { editRows, type HomeRows, type RowSetting } from './api'
import { moveRow, toggleHidden } from './rowLayout'

/** Edit rows: move each series up or down and hide or show it. Each change is saved in Bears
 * right away (so it holds on any browser); showing a hidden series starts a check. */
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

  async function save(next: RowSetting[]) {
    setSaving(true)
    setError(null)
    try {
      onSaved(await editRows(next))
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div role="group" aria-label="Edit rows" className="mb-4 rounded border border-line bg-raised p-3">
      <p className="mb-2 text-xs font-semibold tracking-wide text-muted uppercase">Rows</p>
      <ul className="flex flex-col gap-2">
        {layout.map((row, index) => (
          <li key={row.series} className="flex items-center gap-2 text-sm">
            <button
              type="button"
              className={BUTTON_SECONDARY}
              aria-label={`Move ${row.name} up`}
              disabled={saving || index === 0}
              onClick={() => void save(moveRow(layout, row.series, -1))}
            >
              ↑
            </button>
            <button
              type="button"
              className={BUTTON_SECONDARY}
              aria-label={`Move ${row.name} down`}
              disabled={saving || index === layout.length - 1}
              onClick={() => void save(moveRow(layout, row.series, 1))}
            >
              ↓
            </button>
            <span className={`min-w-0 flex-1 truncate ${row.hidden ? 'text-muted line-through' : ''}`}>{row.name}</span>
            <button
              type="button"
              className={BUTTON_SECONDARY}
              aria-label={`${row.hidden ? 'Show' : 'Hide'} ${row.name}`}
              disabled={saving}
              onClick={() => void save(toggleHidden(layout, row.series))}
            >
              {row.hidden ? 'Show' : 'Hide'}
            </button>
          </li>
        ))}
      </ul>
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
