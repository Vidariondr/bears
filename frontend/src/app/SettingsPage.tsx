import { useEffect, useState } from 'react'
import { refresh as checkListenBrainz, USERNAME_SETTING } from '../modules/discovery/api'
import DownloaderSettings from '../modules/downloader/DownloaderSettings'
import { apiGet, apiPut } from '../shared/api'
import { errorDetail } from '../shared/errorDetail'
import { useEnabledModules } from '../shared/modules'

const LAYOUT_FIELDS = ['album_artist', 'album', 'album_comment', 'track', 'disc', 'disc_of_many', 'title', 'ext']
// A Picard-style layout: the Release's comment after the album, Disc N folders for multi-disc albums.
const PICARD_EXAMPLE = '{album_artist}/{album}[ ({album_comment})]/[Disc {disc_of_many}/]{track:02d} - {title}.{ext}'

// Cover art mode (GLOSSARY.md): where Bears keeps cover art.
const COVER_ART_MODES = [
  { value: 'embedded', label: 'Inside each file', hint: 'Every track carries its own cover.' },
  {
    value: 'file',
    label: 'Image in the album folder',
    hint: 'One cover.jpg or cover.png per album folder; covers inside the files are cleared.',
  },
]

export default function SettingsPage() {
  const [settings, setSettings] = useState<Record<string, string> | null>(null)
  const [layoutTemplate, setLayoutTemplate] = useState('')
  const [coverArtMode, setCoverArtMode] = useState('embedded')
  const [replayGain, setReplayGain] = useState(true)
  const [windowsNames, setWindowsNames] = useState(true)
  const [listenBrainzUser, setListenBrainzUser] = useState('')
  const modules = useEnabledModules()
  const [saving, setSaving] = useState(false)
  const [savedAt, setSavedAt] = useState<number | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [saveError, setSaveError] = useState<string | null>(null)
  // Bumped by Retry to run the load again.
  const [loadAttempt, setLoadAttempt] = useState(0)

  useEffect(() => {
    let cancelled = false
    apiGet<Record<string, string>>('/settings')
      .then((data) => {
        if (cancelled) return
        setSettings(data)
        setLayoutTemplate(data['library.layout_template'] ?? '')
        setCoverArtMode(data['library.cover_art_mode'] ?? 'embedded')
        setReplayGain(data['library.replaygain'] !== 'off')
        setWindowsNames(data['library.windows_compatible_names'] !== 'off')
        setListenBrainzUser(data[USERNAME_SETTING] ?? '')
      })
      .catch((err) => {
        if (!cancelled) setLoadError(errorDetail(err))
      })
    return () => {
      cancelled = true
    }
  }, [loadAttempt])

  function retryLoad() {
    setLoadError(null)
    setLoadAttempt((n) => n + 1)
  }

  async function handleSave() {
    setSaving(true)
    setSavedAt(null)
    setSaveError(null)
    try {
      const values: Record<string, string> = {
        'library.layout_template': layoutTemplate,
        'library.windows_compatible_names': windowsNames ? 'on' : 'off',
        'library.cover_art_mode': coverArtMode,
        'library.replaygain': replayGain ? 'on' : 'off',
        [USERNAME_SETTING]: listenBrainzUser.trim(),
      }
      const userChanged = values[USERNAME_SETTING] !== (settings?.[USERNAME_SETTING] ?? '')
      // One at a time, in order: each response is the full settings map, so the last one wins.
      let updated: Record<string, string> | null = null
      for (const [key, value] of Object.entries(values)) {
        updated = await apiPut<Record<string, string>>(`/settings/${key}`, { value })
      }
      setSettings(updated)
      setSavedAt(Date.now())
      // A new username: look for its playlists now rather than at the next daily check.
      if (userChanged && values[USERNAME_SETTING] !== '' && modules?.discovery) {
        void checkListenBrainz().catch(() => undefined)
      }
    } catch (err) {
      setSaveError(errorDetail(err))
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

      {loadError !== null ? (
        <div role="alert" className="flex flex-wrap items-center gap-3 rounded border border-danger/60 bg-danger/10 p-3 text-sm text-danger">
          <p className="min-w-0 flex-1 break-words">Couldn't load settings: {loadError}</p>
          <button
            type="button"
            onClick={retryLoad}
            className="rounded border border-line bg-raised px-3 py-1 text-sm text-fg hover:bg-fg/5"
          >
            Retry
          </button>
        </div>
      ) : settings === null ? (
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
                Where the importer, and later the Library, place accepted tracks in the library.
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
              <p className="text-xs text-muted">
                A part in <code className="font-mono text-fg">[ ]</code> appears only when every field in it has a
                value: <code className="font-mono text-fg">{'{album_comment}'}</code> is the release's comment
                (&ldquo;Streaming release&rdquo;), <code className="font-mono text-fg">{'{disc_of_many}'}</code> the
                disc number on an album of more than one disc. Write <code className="font-mono text-fg">[[</code>{' '}
                and <code className="font-mono text-fg">]]</code> for brackets in a name. Picard&rsquo;s layout, for
                example: <code className="break-all font-mono text-fg">{PICARD_EXAMPLE}</code>
              </p>
              <label className="flex items-start gap-2 text-sm">
                <input
                  id="windows-compatible-names"
                  type="checkbox"
                  checked={windowsNames}
                  onChange={(e) => setWindowsNames(e.target.checked)}
                  className="mt-1 accent-accent"
                />
                <span>
                  <span className="font-semibold">Windows-compatible file names</span>
                  <span className="block text-xs text-muted">
                    Replace : * ? " &lt; &gt; | with _ in folder and file names, as Picard does.
                    Turn off to keep those characters. Changing this moves no files by itself: a
                    track moves only when an edit changes where the layout puts it.
                  </span>
                </span>
              </label>
            </div>
          </div>

          <fieldset
            aria-labelledby="cover-art-label"
            className="grid gap-x-6 gap-y-2 border-t border-line px-4 py-4 md:grid-cols-[13rem_minmax(0,1fr)]">
            <div className="space-y-1">
              <p id="cover-art-label" className="block text-sm font-semibold">
                Cover art
              </p>
              <p className="text-xs text-muted">Where accepted tracks keep their cover.</p>
            </div>
            <div className="min-w-0 space-y-2">
              {COVER_ART_MODES.map((mode) => (
                <label key={mode.value} className="flex items-start gap-2 text-sm">
                  <input
                    type="radio"
                    name="cover-art-mode"
                    value={mode.value}
                    checked={coverArtMode === mode.value}
                    onChange={() => setCoverArtMode(mode.value)}
                    className="mt-1 accent-accent"
                  />
                  <span>
                    <span className="font-semibold">{mode.label}</span>
                    <span className="block text-xs text-muted">{mode.hint}</span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>

          <div className="grid gap-x-6 gap-y-2 border-t border-line px-4 py-4 md:grid-cols-[13rem_minmax(0,1fr)]">
            <div className="space-y-1">
              <p className="block text-sm font-semibold">ReplayGain</p>
              <p className="text-xs text-muted">
                So players can play every track at a similar volume.
              </p>
            </div>
            <div className="min-w-0">
              <label className="flex items-start gap-2 text-sm">
                <input
                  id="replaygain"
                  type="checkbox"
                  checked={replayGain}
                  onChange={(e) => setReplayGain(e.target.checked)}
                  className="mt-1 accent-accent"
                />
                <span>
                  <span className="font-semibold">Measure loudness on Accept</span>
                  <span className="block text-xs text-muted">
                    Writes ReplayGain track gain into each accepted track, replacing any it came
                    with, and removes album gain it brought along. Off leaves a file's own
                    ReplayGain as it is.
                  </span>
                </span>
              </label>
            </div>
          </div>

          <h2 className="border-y border-line px-4 py-2 text-sm font-semibold">Discovery</h2>

          <div className="grid gap-x-6 gap-y-2 px-4 py-4 md:grid-cols-[13rem_minmax(0,1fr)]">
            <div className="space-y-1">
              <label className="block text-sm font-semibold" htmlFor="listenbrainz-username">
                ListenBrainz username
              </label>
              <p className="text-xs text-muted">
                Whose ListenBrainz playlists Discovery shows. Public playlists need no password.
              </p>
            </div>
            <div className="min-w-0">
              <input
                id="listenbrainz-username"
                spellCheck={false}
                autoComplete="off"
                className="w-full rounded border border-line bg-surface px-2 py-1.5 text-sm text-fg"
                value={listenBrainzUser}
                onChange={(e) => setListenBrainzUser(e.target.value)}
              />
            </div>
          </div>

          {modules?.downloader && <DownloaderSettings />}

          <div className="flex items-center justify-end gap-3 border-t border-line px-4 py-2">
            {saveError !== null && (
              <span role="alert" className="min-w-0 break-words text-xs text-danger">
                Couldn't save: {saveError}
              </span>
            )}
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
