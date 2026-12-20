import { useEffect, useState } from 'react'
import type { TagsOverride, TrackCandidate } from './api'
import {
  BUTTON_PRIMARY,
  BUTTON_SECONDARY,
  FORM_FIELDS,
  INPUT,
  NAME_SEPARATOR,
  buildOverride,
  formFromCandidate,
} from './tagFields'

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
      className="space-y-2 rounded border border-line p-2"
      onSubmit={(e) => {
        e.preventDefault()
        onSaveAndAccept(buildOverride(form))
      }}
    >
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {FORM_FIELDS.map(([key, label]) => {
          const isList = key === 'artists' || key === 'album_artists'
          return (
            <label
              key={key}
              className={`flex flex-col text-xs text-muted ${isList ? 'col-span-2 sm:col-span-3' : ''}`}
            >
              {label}
              <input
                type={key === 'track' || key === 'disc' || key === 'year' ? 'number' : 'text'}
                value={form[key]}
                placeholder={isList ? `Name${NAME_SEPARATOR}Name` : undefined}
                aria-describedby={isList ? 'separate-artists-hint' : undefined}
                onChange={(e) => setForm((prev) => ({ ...prev, [key]: e.target.value }))}
                className={INPUT}
              />
            </label>
          )
        })}
      </div>
      <p id="separate-artists-hint" className="text-xs text-muted">
        One name per artist Navidrome should create, separated by “{NAME_SEPARATOR.trim()}”. Leave
        empty to let Navidrome split the artist itself.
      </p>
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
