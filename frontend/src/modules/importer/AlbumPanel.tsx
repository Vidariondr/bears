import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../../shared/api'
import { errorDetail } from '../../shared/errorDetail'
import {
  acceptAlbum,
  breakUpAlbum,
  checkAlbumLibrary,
  chooseAlbumRelease,
  getAlbumAccept,
  getIncomingAlbum,
  placeAlbumMember,
  rejectAlbum,
  rejectPending,
  retryPending,
  takeOutOfAlbum,
  type AlbumCandidate,
  type AlbumLibraryRow,
  type IncomingAlbumDetail,
} from './api'
import { acceptButtonText } from './albumActions'
import { AlbumBand } from './AlbumBand'
import { AlbumTracklist } from './AlbumTracklist'
import { MemberDetail } from './MemberDetail'
import { ReleaseColumn } from './ReleaseColumn'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from './tagFields'

const PROGRESS_POLL_MS = 1000

type Props = {
  albumId: string
  /** Changes whenever a member changes (finishes matching, joins, leaves): the panel reloads. */
  membersKey: string
  /** The file to open inline (a member's row was clicked in the list); null for none. */
  openMemberId: string | null
  /** Members or the album changed here (taken out, rejected, accepted, broken up): the page
   * reloads its list. */
  onChanged: () => void
}

/**
 * The album panel of an Incoming album: the band (Accept album, Reject album, Break up, and
 * what holds Accept back), then two columns, Release (its album Candidates and a search box)
 * and Tracks (the chosen Release's tracklist with each file on its track; a file opens inline
 * with its track picker and detail).
 */
export function AlbumPanel({ albumId, membersKey, openMemberId, onChanged }: Props) {
  const [album, setAlbum] = useState<IncomingAlbumDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [choosing, setChoosing] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [open, setOpen] = useState<string | null>(openMemberId)
  const [library, setLibrary] = useState<AlbumLibraryRow[]>([])

  useEffect(() => setOpen(openMemberId), [openMemberId])

  const load = useCallback(async () => {
    try {
      setAlbum(await getIncomingAlbum(albumId))
      setError(null)
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) onChanged()
      else setError(errorDetail(err))
    }
  }, [albumId, onChanged])

  const running = album?.accept?.status === 'running'
  // While Accept album runs, its members leave one by one: the progress poll below follows
  // it instead, so the panel isn't reloaded as the album empties.
  const runningRef = useRef(running)
  runningRef.current = running
  useEffect(() => {
    if (!runningRef.current) void load()
  }, [load, membersKey])

  // Follow Accept album's progress; once it stops, reload what's left (after a failure) or
  // let the page drop the album (every file in).
  useEffect(() => {
    if (!running) return
    setOpen(null) // its file is about to move: no player on it
    const interval = setInterval(() => {
      getAlbumAccept(albumId)
        .then((accept) => {
          if (accept.status === 'running') {
            setAlbum((prev) => (prev ? { ...prev, accept } : prev))
          } else if (accept.status === 'failed') {
            void load()
            onChanged()
          } else {
            onChanged()
          }
        })
        .catch((err: unknown) => setError(errorDetail(err)))
    }, PROGRESS_POLL_MS)
    return () => clearInterval(interval)
  }, [running, albumId, load, onChanged])

  // The library check, once nothing else holds Accept album back: re-run whenever a file moves.
  const placementKey = album?.tracks?.map((t) => t.member_ids.join(',')).join('|') ?? ''
  const ready = album !== null && album.blockers.length === 0 && !running
  useEffect(() => {
    if (!ready) {
      setLibrary([])
      return
    }
    let stale = false
    checkAlbumLibrary(albumId)
      .then((check) => !stale && setLibrary(check.rows))
      .catch((err: unknown) => !stale && setError(errorDetail(err)))
    return () => {
      stale = true
    }
  }, [albumId, ready, placementKey])

  /** Run an action; one that answers with the album panel shows it at once. */
  async function act(action: () => Promise<unknown>, changesList = false) {
    setBusy(true)
    try {
      const result = await action()
      if (result && typeof result === 'object' && 'members' in result) setAlbum(result as IncomingAlbumDetail)
      setError(null)
      if (changesList) onChanged()
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setBusy(false)
    }
  }

  async function choose(candidate: AlbumCandidate) {
    setChoosing(candidate.id)
    await act(() => chooseAlbumRelease(albumId, candidate))
    setChoosing(null)
  }

  if (album === null) {
    return (
      <div className="min-w-0 rounded border border-line p-3">
        {error ? <p className="text-sm text-danger">{error}</p> : <p className="text-sm text-muted">Loading…</p>}
      </div>
    )
  }
  const chosen = album.candidates.find((c) => c.id === album.chosen_id) ?? null
  const replacing = library.filter((r) => r.exists)
  const numberTaken = library.filter((r) => r.track_number_taken)
  const accept = album.accept?.status === 'done' ? null : album.accept
  const acceptDisabled = busy || running || album.blockers.length > 0

  const actions = (
    <>
      <button
        type="button"
        disabled={acceptDisabled}
        title={album.blockers.join('; ') || undefined}
        onClick={() => act(() => acceptAlbum(albumId, replacing.length > 0))}
        className={BUTTON_PRIMARY}
      >
        {acceptButtonText(accept, replacing.length > 0)}
      </button>
      <button
        type="button"
        disabled={busy || running}
        onClick={() => act(() => rejectAlbum(albumId), true)}
        className={BUTTON_SECONDARY}
      >
        Reject album
      </button>
      <button
        type="button"
        disabled={busy || running}
        onClick={() => act(() => breakUpAlbum(albumId), true)}
        className={BUTTON_SECONDARY}
      >
        Break up
      </button>
    </>
  )

  const notices = (
    <div className="space-y-1 text-xs">
      {album.blockers.length > 0 && !running && (
        <p data-album-blockers="" className="text-warning">
          Accept album waits: {album.blockers.join(' · ')}
        </p>
      )}
      {accept?.status === 'failed' && accept.error && (
        <p role="alert" className="text-danger">
          {accept.error} {accept.done} of {accept.total} files are in.
        </p>
      )}
      {album.accept?.warnings.map((w) => (
        <p key={w} className="text-warning">
          {w}
        </p>
      ))}
      {replacing.length > 0 && (
        <div data-album-replaces="" className="text-warning">
          <p className="font-semibold">Already in your library:</p>
          <ul>
            {replacing.map((r) => (
              <li key={r.member_id} title={r.pid_reason ?? undefined} className="break-words">
                {r.file_name} → {r.target_path}. {r.replace_verdict}
              </li>
            ))}
          </ul>
        </div>
      )}
      {numberTaken.length > 0 && (
        <ul className="text-warning">
          {numberTaken.map((r) => (
            <li key={r.member_id} className="break-words">
              {r.file_name}: the album in your Library already has a track with its number.
            </li>
          ))}
        </ul>
      )}
    </div>
  )

  return (
    // No overflow-hidden here: it would stop the band from sticking.
    <div data-album-panel={album.id} className="@container min-w-0 rounded border border-line">
      <AlbumBand album={album} chosen={chosen} actions={actions} notices={notices} />
      <div className="grid grid-cols-1 gap-4 p-3 @3xl:grid-cols-[2fr_3fr]">
        {error && <p className="text-sm text-danger @3xl:col-span-2">{error}</p>}
        <ReleaseColumn album={album} choosing={choosing} onChoose={choose} />
        <AlbumTracklist
          album={album}
          openMemberId={open}
          onOpen={setOpen}
          detail={(member) =>
            album.tracks && (
              <MemberDetail
                member={member}
                tracks={album.tracks}
                busy={busy || running}
                onPlace={(track) => act(() => placeAlbumMember(albumId, member.id, track))}
                onTakeOut={() => act(() => takeOutOfAlbum(albumId, member.id), true)}
                onReject={() => act(() => rejectPending(member.id), true)}
                onRetry={() => act(() => retryPending(member.id), true)}
                onClose={() => setOpen(null)}
              />
            )
          }
        />
      </div>
    </div>
  )
}
