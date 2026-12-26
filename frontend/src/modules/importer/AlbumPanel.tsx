import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../../shared/api'
import { errorDetail } from '../../shared/errorDetail'
import {
  acceptAlbum,
  breakUpAlbum,
  checkAlbumLibrary,
  chooseAlbumRelease,
  editAlbumTags,
  getAlbumAccept,
  getIncomingAlbum,
  placeAlbumMember,
  rejectAlbum,
  rejectPending,
  retryPending,
  saveTagByHand,
  startTagByHand,
  takeOutOfAlbum,
  type AlbumCandidate,
  type AlbumLibraryRow,
  type IncomingAlbumDetail,
} from './api'
import { acceptButtonText } from './albumActions'
import {
  EMPTY_DRAFT,
  draftFromEdits,
  editCount,
  editCountText,
  editsFromDraft,
  handDraft,
  handFromDraft,
  shownAlbum,
  shownTrack,
  withAlbumField,
  withTrackField,
  type EditsDraft,
  type HandDraft,
  type ReleaseAlbum,
} from './albumTagEdits'
import { AlbumBand } from './AlbumBand'
import { AlbumFieldsForm, TrackFieldsForm } from './AlbumTagForm'
import { HandTagForm } from './HandTagForm'
import { AlbumTracklist } from './AlbumTracklist'
import { MemberDetail } from './MemberDetail'
import { ReleaseColumn } from './ReleaseColumn'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from './tagFields'
import { useDebouncedSave } from './useDebouncedSave'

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
 * with its track picker and detail). Edit tags turns the album fields and each track into a
 * form over the Release's tags; Tag by hand drops the Release for a hand-filled form. Both are
 * saved as the user types.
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

  // Edit tags (a draft of only the edited fields) and Tag by hand's form, saved as typed.
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState<EditsDraft>(EMPTY_DRAFT)
  const [hand, setHand] = useState<HandDraft | null>(null)
  const editingRef = useRef(editing)
  editingRef.current = editing
  const storedEdits = album?.tag_edits
  useEffect(() => {
    if (storedEdits && !editingRef.current) setDraft(draftFromEdits(storedEdits))
  }, [storedEdits])
  const storedHand = album?.tag_by_hand
  const handMembers = storedHand?.rows.map((r) => r.member_id).join(',') ?? null
  useEffect(() => {
    // Kept while the user types; taken afresh when it starts, ends, or a member joins or leaves.
    setHand((prev) =>
      storedHand == null
        ? null
        : prev && prev.rows.map((r) => r.member_id).join(',') === handMembers
          ? prev
          : handDraft(storedHand),
    )
  }, [storedHand, handMembers])

  const editsSaver = useDebouncedSave<EditsDraft>(async (value) => {
    try {
      setAlbum(await editAlbumTags(albumId, editsFromDraft(value)))
      setError(null)
    } catch (err) {
      setError(errorDetail(err))
    }
  })
  const handSaver = useDebouncedSave<HandDraft>(async (value) => {
    try {
      setAlbum(await saveTagByHand(albumId, handFromDraft(value)))
      setError(null)
    } catch (err) {
      setError(errorDetail(err))
    }
  })
  function changeDraft(next: EditsDraft) {
    setDraft(next)
    editsSaver.schedule(next)
  }
  function changeHand(next: HandDraft) {
    setHand(next)
    handSaver.schedule(next)
  }

  // The library check, once nothing else holds Accept album back: re-run whenever a file moves
  // or its tags (and so its library path) change.
  const placementKey = [
    album?.tracks?.map((t) => t.member_ids.join(',')).join('|') ?? '',
    JSON.stringify(album?.tag_edits ?? null),
    JSON.stringify(album?.tag_by_hand ?? null),
  ].join('#')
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

  /** Leaving the Release's tags drops the edits: ask first. */
  function dropEdits(): boolean {
    const count = editCount(draft)
    if (count > 0 && !window.confirm(`Drop your ${count} ${count === 1 ? 'edit' : 'edits'}?`)) return false
    editsSaver.cancel()
    handSaver.cancel()
    setEditing(false)
    setDraft(EMPTY_DRAFT)
    return true
  }

  async function choose(candidate: AlbumCandidate) {
    if (!dropEdits()) return
    setChoosing(candidate.id)
    await act(() => chooseAlbumRelease(albumId, candidate))
    setChoosing(null)
  }

  async function tagByHand() {
    if (album?.tag_by_hand || !dropEdits()) return
    await act(() => startTagByHand(albumId))
  }

  async function acceptNow(force: boolean) {
    await editsSaver.flush()
    await handSaver.flush()
    await act(() => acceptAlbum(albumId, force))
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
        onClick={() => void acceptNow(replacing.length > 0)}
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

  const release: ReleaseAlbum = {
    album: album.album,
    album_artist: album.album_artist,
    album_artists: album.album_artists,
    year: chosen?.date ? Number(chosen.date.slice(0, 4)) || null : null,
  }
  const edited = shownAlbum(release, draft)
  const edits = editCountText(editCount(draft))
  // The band names the album as Accept album will write it.
  const banded = hand
    ? { ...album, album: hand.album.album || album.album, album_artist: hand.album.album_artist || null, album_artists: [] }
    : { ...album, album: edited.album || null, album_artist: edited.album_artist || null, album_artists: edited.album_artists }

  function memberDetail(member: IncomingAlbumDetail['members'][number]) {
    return (
      <MemberDetail
        member={member}
        tracks={album?.tracks ?? null}
        busy={busy || running}
        onPlace={(track) => act(() => placeAlbumMember(albumId, member.id, track))}
        onTakeOut={() => act(() => takeOutOfAlbum(albumId, member.id), true)}
        onReject={() => act(() => rejectPending(member.id), true)}
        onRetry={() => act(() => retryPending(member.id), true)}
        onClose={() => setOpen(null)}
      />
    )
  }

  const notices = (
    <div className="space-y-1 text-xs">
      {edits && !hand && (
        <p data-tags-edited="" className="font-semibold text-accent">
          {edits}
        </p>
      )}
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
      <AlbumBand album={banded} actions={actions} notices={notices} onAlbumUpdated={setAlbum} />
      <div className="grid grid-cols-1 gap-4 p-3 @3xl:grid-cols-[2fr_3fr]">
        {error && <p className="text-sm text-danger @3xl:col-span-2">{error}</p>}
        <ReleaseColumn album={album} choosing={choosing} onChoose={choose} onTagByHand={() => void tagByHand()} />
        {hand ? (
          <HandTagForm
            draft={hand}
            members={album.members}
            onChange={changeHand}
            openMemberId={open}
            onOpen={setOpen}
            detail={memberDetail}
          />
        ) : (
          <AlbumTracklist
            album={album}
            openMemberId={open}
            onOpen={setOpen}
            detail={(member) => album.tracks && memberDetail(member)}
            albumArtist={edited.album_artist || null}
            shown={(track) => shownTrack(track, draft)}
            editor={
              editing
                ? (track) => (
                    <TrackFieldsForm
                      track={track}
                      draft={draft}
                      onChange={(field, value) => changeDraft(withTrackField(draft, track, field, value))}
                    />
                  )
                : undefined
            }
            above={
              editing && (
                <AlbumFieldsForm
                  release={release}
                  draft={draft}
                  onChange={(field, value) => changeDraft(withAlbumField(draft, release, field, value))}
                />
              )
            }
            headingActions={
              album.tracks &&
              (editing ? (
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={editCount(draft) === 0}
                    onClick={() => changeDraft(EMPTY_DRAFT)}
                    className={BUTTON_SECONDARY}
                  >
                    Undo my changes
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setEditing(false)
                      void editsSaver.flush()
                    }}
                    className={BUTTON_PRIMARY}
                  >
                    Done
                  </button>
                </div>
              ) : (
                <button type="button" disabled={running} onClick={() => setEditing(true)} className={BUTTON_SECONDARY}>
                  Edit tags
                </button>
              ))
            }
          />
        )}
      </div>
    </div>
  )
}
