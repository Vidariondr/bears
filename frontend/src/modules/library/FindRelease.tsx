import { type FormEvent, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { BUTTON_PRIMARY, BUTTON_SECONDARY, INPUT } from '../../shared/controls'
import { DIALOG_CLASS, useBackdropClose } from '../../shared/dialog'
import { errorDetail } from '../../shared/errorDetail'
import {
  linkRelease,
  previewRelease,
  searchReleases,
  type AlbumDetail,
  type AlbumRelease,
  type LibraryTrack,
  type ReleasePreview,
  type ReleaseRef,
  type ReleaseResult,
  type ReleaseSearch,
} from './api'
import { previewPairs, resultDetails } from './findRelease'
import { RELEASE_SOURCE_NAMES } from './releaseRows'
import { trackLength } from '../../shared/trackLength'

const WIDE_DIALOG = DIALOG_CLASS.replace('w-[min(40rem,calc(100vw-2rem))]', 'w-[min(56rem,calc(100vw-2rem))]')

type Props = {
  album: AlbumDetail
  /** The album is linked now. */
  onLinked: (release: AlbumRelease) => void
  /** Start from these results (Link all's, for an ambiguous album) instead of searching. */
  initialResults?: ReleaseResult[]
}

/** "Find Release" on an unlinked album, and its dialog: MusicBrainz and Deezer searched for the
 * album artist and album (editable), best fit first, or a pasted release link; picking one
 * previews its tracklist next to the album's files before "Link". */
export function FindRelease({
  album,
  onLinked,
  initialResults,
  label = 'Find Release',
  startOpen = false,
}: Props & { label?: string; startOpen?: boolean }) {
  const [open, setOpen] = useState(startOpen)
  return (
    <>
      <button type="button" aria-haspopup="dialog" onClick={() => setOpen(true)} className={BUTTON_SECONDARY}>
        {label}
      </button>
      {open &&
        createPortal(
          <FindReleaseDialog
            album={album}
            onLinked={onLinked}
            initialResults={initialResults}
            onClose={() => setOpen(false)}
          />,
          document.body,
        )}
    </>
  )
}

type Search = { state: 'searching' } | { state: 'done'; search: ReleaseSearch } | { state: 'failed'; error: string }
type Preview =
  | { state: 'none' }
  | { state: 'loading'; key: string }
  | { state: 'loaded'; key: string; preview: ReleasePreview }
  | { state: 'failed'; key: string; error: string }

function FindReleaseDialog({ album, onLinked, initialResults, onClose }: Props & { onClose: () => void }) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const backdropClose = useBackdropClose()
  const [artist, setArtist] = useState(album.album_artist ?? '')
  const [title, setTitle] = useState(album.album ?? '')
  const [search, setSearch] = useState<Search>(
    initialResults
      ? {
          state: 'done',
          search: { artist: album.album_artist ?? '', album: album.album ?? '', results: initialResults, failed: [] },
        }
      : { state: 'searching' },
  )
  const [pasted, setPasted] = useState('')
  const [preview, setPreview] = useState<Preview>({ state: 'none' })
  const [linking, setLinking] = useState(false)
  const [linkError, setLinkError] = useState<string | null>(null)
  const latestPreview = useRef('')

  useEffect(() => {
    dialogRef.current?.showModal()
  }, [])

  function runSearch(query: { artist?: string; album?: string }) {
    setSearch({ state: 'searching' })
    searchReleases(album.id, query)
      .then((found) => setSearch({ state: 'done', search: found }))
      .catch((err) => setSearch({ state: 'failed', error: errorDetail(err) }))
  }

  // The album's own artist and title, searched as soon as the dialog opens (unless it starts
  // from given results).
  const searchOnOpen = initialResults === undefined
  useEffect(() => {
    if (!searchOnOpen) return
    searchReleases(album.id, {})
      .then((found) => setSearch({ state: 'done', search: found }))
      .catch((err) => setSearch({ state: 'failed', error: errorDetail(err) }))
  }, [album.id, searchOnOpen])

  function show(key: string, ref: ReleaseRef) {
    latestPreview.current = key
    setLinkError(null)
    setPreview({ state: 'loading', key })
    previewRelease(album.id, ref)
      .then((loaded) => {
        if (latestPreview.current === key) setPreview({ state: 'loaded', key, preview: loaded })
      })
      .catch((err) => {
        if (latestPreview.current === key) setPreview({ state: 'failed', key, error: errorDetail(err) })
      })
  }

  function submitSearch(e: FormEvent) {
    e.preventDefault()
    runSearch({ artist, album: title })
  }

  function submitPaste(e: FormEvent) {
    e.preventDefault()
    if (pasted.trim()) show(`pasted:${pasted.trim()}`, { ref: pasted.trim() })
  }

  async function link(loaded: ReleasePreview) {
    setLinking(true)
    setLinkError(null)
    try {
      const release = await linkRelease(album.id, loaded.source, loaded.release_id)
      dialogRef.current?.close()
      onLinked(release)
    } catch (err) {
      setLinkError(errorDetail(err))
    } finally {
      setLinking(false)
    }
  }

  const selectedKey = preview.state === 'none' ? null : preview.key
  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="find-release-title"
      onClose={onClose}
      {...backdropClose}
      className={WIDE_DIALOG}
    >
      <div className="space-y-3 p-4 text-sm">
        <div className="flex items-center justify-between gap-2">
          <h2 id="find-release-title" className="font-semibold">
            Find Release
          </h2>
          <button type="button" onClick={() => dialogRef.current?.close()} className={BUTTON_SECONDARY}>
            Close
          </button>
        </div>
        <form onSubmit={submitSearch} className="flex flex-wrap items-end gap-2">
          <label className="flex min-w-0 flex-1 flex-col gap-0.5 text-xs text-muted">
            Album artist
            <input value={artist} onChange={(e) => setArtist(e.target.value)} className={INPUT} />
          </label>
          <label className="flex min-w-0 flex-1 flex-col gap-0.5 text-xs text-muted">
            Album
            <input value={title} onChange={(e) => setTitle(e.target.value)} className={INPUT} />
          </label>
          <button type="submit" disabled={search.state === 'searching'} className={BUTTON_SECONDARY}>
            Search
          </button>
        </form>
        <form onSubmit={submitPaste} className="flex flex-wrap items-end gap-2">
          <label className="flex min-w-0 flex-1 flex-col gap-0.5 text-xs text-muted">
            Or paste a MusicBrainz or Deezer release link
            <input
              value={pasted}
              onChange={(e) => setPasted(e.target.value)}
              placeholder="https://musicbrainz.org/release/…"
              className={INPUT}
            />
          </label>
          <button type="submit" disabled={!pasted.trim()} className={BUTTON_SECONDARY}>
            Preview
          </button>
        </form>
        <div className="grid gap-3 md:grid-cols-2">
          <section aria-label="Search results" className="min-w-0 space-y-1">
            {search.state === 'searching' && <p className="text-muted">Searching for releases…</p>}
            {search.state === 'failed' && <p className="text-danger">{search.error}</p>}
            {search.state === 'done' && (
              <>
                {search.search.failed.map((message) => (
                  <p key={message} className="text-warning">
                    {message}
                  </p>
                ))}
                {search.search.results.length === 0 && <p className="text-muted">No Releases found.</p>}
                <ul className="max-h-[50vh] space-y-1 overflow-y-auto">
                  {search.search.results.map((result) => {
                    const key = `${result.source}:${result.release_id}`
                    return (
                      <li key={key}>
                        <button
                          type="button"
                          aria-pressed={selectedKey === key}
                          onClick={() => show(key, { source: result.source, release_id: result.release_id })}
                          className={`w-full rounded border px-2 py-1 text-left hover:bg-fg/5 ${selectedKey === key ? 'border-accent' : 'border-line'}`}
                        >
                          <span className="block font-semibold break-words">{result.title ?? 'Untitled Release'}</span>
                          <span className="block text-xs break-words text-muted">
                            {result.artist && <>{result.artist} · </>}
                            {resultDetails(result)}
                          </span>
                        </button>
                      </li>
                    )
                  })}
                </ul>
              </>
            )}
          </section>
          <section aria-label="Release preview" className="min-w-0 space-y-2">
            {preview.state === 'none' && <p className="text-muted">Pick a Release to see its tracks next to yours.</p>}
            {preview.state === 'loading' && <p className="text-muted">Loading the Release…</p>}
            {preview.state === 'failed' && <p className="text-danger">{preview.error}</p>}
            {preview.state === 'loaded' && (
              <ReleasePreviewPanel
                album={album}
                preview={preview.preview}
                linking={linking}
                error={linkError}
                onLink={() => link(preview.preview)}
              />
            )}
          </section>
        </div>
      </div>
    </dialog>
  )
}

function ReleasePreviewPanel({
  album,
  preview,
  linking,
  error,
  onLink,
}: {
  album: AlbumDetail
  preview: ReleasePreview
  linking: boolean
  error: string | null
  onLink: () => void
}) {
  return (
    <>
      <p>
        <a href={preview.url} target="_blank" rel="noreferrer" className="font-semibold break-words hover:underline">
          {preview.title ?? 'Untitled Release'}
        </a>
        <span className="block text-xs text-muted">
          {[preview.date, preview.type, RELEASE_SOURCE_NAMES[preview.source]].filter(Boolean).join(' · ')}
        </span>
      </p>
      <ReleasePairs preview={preview} tracks={album.tracks} />
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" disabled={linking} onClick={onLink} className={BUTTON_PRIMARY}>
          {linking ? 'Linking…' : 'Link this Release'}
        </button>
        <span className="text-xs text-muted">Only Bears keeps this link: no file changes.</span>
      </div>
    </>
  )
}

/** A Release's tracklist next to the album's files: what matches, the Missing tracks it would
 * add and the files that aren't on it. */
export function ReleasePairs({ preview, tracks }: { preview: ReleasePreview; tracks: LibraryTrack[] }) {
  const pairs = previewPairs(preview, tracks)
  const multiDisc = preview.tracks.some((t) => t.disc > 1)
  return (
    <>
      <p className="text-xs">
        {preview.matched} of {tracks.length} files match ·{' '}
        {pairs.missing === 0 ? 'no Missing tracks' : `adds ${pairs.missing} Missing ${pairs.missing === 1 ? 'track' : 'tracks'}`}
      </p>
      <table aria-label="Release tracks next to yours" className="w-full text-xs">
        <thead>
          <tr className="text-left text-muted">
            <th className="w-8 font-normal" />
            <th className="font-normal">Release</th>
            <th className="font-normal">Your file</th>
          </tr>
        </thead>
        <tbody>
          {pairs.rows.map(({ release, file }) => (
            <tr key={`${release.disc}-${release.position}`} className="border-t border-line align-top">
              <td className="py-0.5 pr-1 text-right text-muted tabular-nums">
                {multiDisc ? `${release.disc}-` : ''}
                {release.position}
              </td>
              <td className="py-0.5 pr-2 break-words">
                {release.title ?? 'no title'}{' '}
                <span className="text-muted tabular-nums">{trackLength(release.length)}</span>
              </td>
              <td className="py-0.5 break-words">
                {file ? (
                  (file.title ?? <span className="text-muted italic">no title</span>)
                ) : (
                  <span className="text-muted italic">missing</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {pairs.notOnRelease.length > 0 && (
        <div className="text-xs">
          <p className="text-warning">Not on this Release:</p>
          <ul className="ml-4 list-disc break-words">
            {pairs.notOnRelease.map((t) => (
              <li key={t.id}>{t.title ?? 'no title'}</li>
            ))}
          </ul>
        </div>
      )}
    </>
  )
}
