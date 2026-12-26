import { useState, type FormEvent } from 'react'
import { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from '../../shared/controls'
import { errorDetail } from '../../shared/errorDetail'
import { pasteLink, pastePlaylist, type PlaylistConfirmation } from './api'
import { onItsWayRequest } from './pasteRefusal'

/** The box at the top of the Downloader page: a pasted YouTube video downloads at once; a
 * playlist asks first, with how many videos it would download. `onMade` refreshes the page;
 * `onOnItsWay` points at the request a refused video is already on its way as. */
export function PasteBox({ onMade, onOnItsWay }: { onMade: () => Promise<void>; onOnItsWay: (id: number) => void }) {
  const [link, setLink] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [confirm, setConfirm] = useState<{ url: string; playlist: PlaylistConfirmation } | null>(null)

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (err) {
      setError(errorDetail(err))
      const existing = onItsWayRequest(err)
      if (existing !== null) onOnItsWay(existing)
    } finally {
      setBusy(false)
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    const url = link
    void run(async () => {
      const result = await pasteLink(url)
      if (result.confirm) {
        setConfirm({ url, playlist: result.confirm })
        return
      }
      setLink('')
      await onMade()
    })
  }

  function download(url: string) {
    void run(async () => {
      try {
        await pastePlaylist(url)
        setLink('')
      } finally {
        setConfirm(null)
      }
      await onMade()
    })
  }

  return (
    <div className="space-y-2">
      <form onSubmit={submit} className="flex gap-2">
        <input
          type="text"
          inputMode="url"
          value={link}
          onChange={(e) => {
            setLink(e.target.value)
            setConfirm(null)
          }}
          placeholder="Paste a YouTube video or playlist link"
          aria-label="YouTube video or playlist link"
          className={`${INPUT} min-w-0 flex-1`}
        />
        <button type="submit" className={BUTTON_PRIMARY} disabled={busy || link.trim() === '' || confirm !== null}>
          {busy && confirm === null ? 'Reading…' : 'Download'}
        </button>
      </form>
      {confirm && (
        <div role="group" aria-label="Download the playlist" className="flex flex-wrap items-center gap-2 text-sm">
          <span className="min-w-0 break-words">{confirm.playlist.text}</span>
          <button type="button" className={BUTTON_PRIMARY} disabled={busy} onClick={() => download(confirm.url)}>
            {busy ? 'Downloading…' : 'Download'}
          </button>
          <button type="button" className={BUTTON_SECONDARY} disabled={busy} onClick={() => setConfirm(null)}>
            Cancel
          </button>
        </div>
      )}
      {error && (
        <p role="alert" className="text-xs text-danger">
          {error}
        </p>
      )}
    </div>
  )
}
