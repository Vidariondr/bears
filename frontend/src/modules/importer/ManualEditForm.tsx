import { useEffect, useState } from 'react'
import type { TagsOverride, TrackCandidate } from './api'
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FORM_FIELDS, INPUT, buildOverride, formFromCandidate } from './tagFields'

type Props = {
  /** The form is seeded from this Candidate once, when it opens. */
  seed: TrackCandidate | undefined
  busy: boolean
  onSaveAndAccept: (override: TagsOverride) => void
  onCancel: () => void
  /** Called with the current override whenever the form changes (and once on open). */
  onChange?: (override: TagsOverride) => void
}

/** "Edit manually": hand-edit the selected Candidate's tags; editing means committing. */
export function ManualEditForm({ seed, busy, onSaveAndAccept, onCancel, onChange }: Props) {
  const [form, setForm] = useState(() => formFromCandidate(seed))
  useEffect(() => {
    onChange?.(buildOverride(form))
  }, [form]) // only when the form changes, not when the parent re-renders the callback
  return (
    <form
      className="space-y-2 rounded border border-bear-brown-300 p-2"
      onSubmit={(e) => {
        e.preventDefault()
        onSaveAndAccept(buildOverride(form))
      }}
    >
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {FORM_FIELDS.map(([key, label]) => (
          <label key={key} className="flex flex-col text-xs text-bear-brown-500 dark:text-bear-brown-300">
            {label}
            <input
              type={key === 'track' || key === 'year' ? 'number' : 'text'}
              value={form[key]}
              onChange={(e) => setForm((prev) => ({ ...prev, [key]: e.target.value }))}
              className={INPUT}
            />
          </label>
        ))}
      </div>
      <div className="flex gap-2">
        <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
          Save &amp; Accept
        </button>
        <button type="button" onClick={onCancel} className={BUTTON_SECONDARY}>
          Cancel
        </button>
      </div>
    </form>
  )
}
