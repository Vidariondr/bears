import { useEffect, useState } from 'react'
import { apiGet, apiPut } from '../shared/api'

const LAYOUT_FIELDS = ['album_artist', 'album', 'track', 'title', 'ext']

export default function SettingsPage() {
  const [settings, setSettings] = useState<Record<string, string> | null>(null)
  const [layoutTemplate, setLayoutTemplate] = useState('')
  const [saving, setSaving] = useState(false)
  const [savedAt, setSavedAt] = useState<number | null>(null)

  useEffect(() => {
    apiGet<Record<string, string>>('/settings').then((data) => {
      setSettings(data)
      setLayoutTemplate(data['library.layout_template'] ?? '')
    })
  }, [])

  async function handleSave() {
    setSaving(true)
    try {
      const updated = await apiPut<Record<string, string>>('/settings/library.layout_template', {
        value: layoutTemplate,
      })
      setSettings(updated)
      setSavedAt(Date.now())
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="max-w-3xl space-y-4">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold text-fg">Settings</h1>
        <p className="text-muted">
          Shared by every browser that uses this Bears server. Light or dark mode is chosen per
          browser, with the control in the navigation.
        </p>
      </div>

      {settings === null ? (
        <p className="text-muted">Loading settings…</p>
      ) : (
        <div className="rounded border border-line bg-raised">
          <h2 className="border-b border-line px-4 py-2 text-sm font-semibold">Library</h2>

          <div className="grid gap-x-6 gap-y-2 px-4 py-4 md:grid-cols-[13rem_minmax(0,1fr)]">
            <div className="space-y-1">
              <label className="block text-sm font-semibold" htmlFor="layout-template">
                File layout
              </label>
              <p className="text-xs text-muted">
                Where the importer, and later the tag editor, place accepted tracks in the library.
              </p>
            </div>
            <div className="min-w-0 space-y-2">
              <input
                id="layout-template"
                spellCheck={false}
                className="w-full rounded border border-line bg-surface px-2 py-1.5 font-mono text-sm text-fg"
                value={layoutTemplate}
                onChange={(e) => setLayoutTemplate(e.target.value)}
              />
              <p className="flex flex-wrap items-center gap-1 text-xs text-muted">
                <span className="mr-0.5">Fields:</span>
                {LAYOUT_FIELDS.map((field) => (
                  <code key={field} className="rounded bg-fg/5 px-1 py-0.5 font-mono text-fg">
                    {`{${field}}`}
                  </code>
                ))}
              </p>
            </div>
          </div>

          <div className="flex items-center justify-end gap-3 border-t border-line px-4 py-2">
            {savedAt !== null && !saving && (
              <span role="status" className="text-xs text-success">
                Saved
              </span>
            )}
            <button
              type="button"
              onClick={handleSave}
              disabled={saving}
              className="rounded bg-accent px-3 py-1 text-sm font-semibold text-accent-fg hover:brightness-110 disabled:bg-line disabled:text-muted"
            >
              {saving ? 'Saving…' : 'Save'}
            </button>
          </div>
        </div>
      )}
    </section>
  )
}
