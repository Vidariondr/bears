import { useEffect, useState } from 'react'
import { apiGet, apiPut } from '../shared/api'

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

  if (settings === null) {
    return <p className="text-bear-brown-500">Loading settings…</p>
  }

  return (
    <section className="max-w-xl space-y-4">
      <h1 className="text-2xl font-bold text-bear-brown-700 dark:text-bear-yellow-300">Settings</h1>

      <div className="space-y-1">
        <label className="block text-sm font-medium" htmlFor="layout-template">
          Library file layout
        </label>
        <input
          id="layout-template"
          className="w-full rounded border border-bear-brown-300 bg-transparent px-2 py-1 font-mono text-sm"
          value={layoutTemplate}
          onChange={(e) => setLayoutTemplate(e.target.value)}
        />
        <p className="text-xs text-bear-brown-500">
          Available fields: album_artist, album, track, title, ext. Controls where the importer
          and (later) the tag editor place accepted tracks in the library.
        </p>
      </div>

      <button
        type="button"
        onClick={handleSave}
        disabled={saving}
        className="rounded bg-bear-yellow-500 px-3 py-1.5 text-sm font-semibold text-bear-brown-900 hover:bg-bear-yellow-300 disabled:opacity-50"
      >
        {saving ? 'Saving…' : 'Save'}
      </button>
      {savedAt !== null && <span className="ml-2 text-xs text-bear-brown-500">Saved</span>}
    </section>
  )
}
