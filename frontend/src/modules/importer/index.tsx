import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  getCoverArtMode,
  getImporterStatus,
  groupByHand,
  listHandledAlbums,
  listIncomingAlbums,
  listPending,
  listRecentlyHandled,
  rescanImportFolder,
  type CoverArtMode,
  type HandledAlbum,
  type IncomingAlbum,
  type PendingImport,
} from './api'
import type { AcoustidStatus } from '../../shared/api'
import { selectedCandidate } from './candidateSelection'
import { AlbumPanel } from './AlbumPanel'
import { DetailPanel } from './DetailPanel'
import { EmptyState } from './EmptyState'
import { groupIncoming, pickedSingles } from './incomingGroups'
import { IncomingList } from './IncomingList'
import { incomingState, nextAwaitingReview, orderIncoming } from './incomingOrder'
import { RecentlyHandled } from './RecentlyHandled'
import { refreshOrder } from './refreshOrder'
import { BUTTON_SECONDARY } from './tagFields'
import { droppedFiles, UploadButton, UploadPanel, useFileDrop, useUpload } from './UploadControls'

const POLL_INTERVAL_MS = 5000

export default function ImporterPage() {
  // Only the refresh sets these two directly; the page's own writes go through setPending and
  // setAlbums below.
  const [pending, landPending] = useState<PendingImport[] | null>(null)
  const [handled, setHandled] = useState<PendingImport[]>([])
  const [handledAlbums, setHandledAlbums] = useState<HandledAlbum[]>([])
  const [albums, landAlbums] = useState<IncomingAlbum[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  // The Incoming album whose panel is open, instead of one Incoming track's.
  const [selectedAlbumId, setSelectedAlbumId] = useState<string | null>(null)
  // The member shown inline in the album panel (its row in the list was clicked).
  const [openMemberId, setOpenMemberId] = useState<string | null>(null)
  // The picked Candidate's id per Incoming track; ids are stable, so it survives refreshes and
  // the list growing or re-sorting.
  const [pickedCandidate, setPickedCandidate] = useState<Record<string, string>>({})
  // Single tracks ticked for Review as an album.
  const [ticked, setTicked] = useState<string[]>([])
  const [grouping, setGrouping] = useState(false)
  const [rescanning, setRescanning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // From the last Accept, e.g. the track went in without its cover; shown until dismissed.
  const [acceptWarning, setAcceptWarning] = useState<string | null>(null)
  // Why AcoustID isn't matching (off, or a key refused), from the backend; null while it is.
  const [acoustid, setAcoustid] = useState<AcoustidStatus | null>(null)
  // Read once per visit: it only changes in Settings, which remounts this page on the way back.
  const [coverArtMode, setCoverArtMode] = useState<CoverArtMode>('embedded')

  // The 5 s poll and the refresh after each change share these lists: a reply asked for before a
  // newer one landed, or before the page changed them itself, is dropped.
  const [order] = useState(refreshOrder)
  const setPending = order.writes(landPending)
  const setAlbums = order.writes(landAlbums)
  const refresh = useCallback(async () => {
    const ticket = order.ask()
    try {
      const [pendingList, albumList, handledList, handledAlbumList] = await Promise.all([
        listPending(),
        listIncomingAlbums(),
        listRecentlyHandled(),
        listHandledAlbums(),
      ])
      if (!order.lands(ticket)) return
      landPending(pendingList)
      landAlbums(albumList)
      setHandled(handledList)
      setHandledAlbums(handledAlbumList)
    } catch (err) {
      if (order.lands(ticket)) setError(err instanceof Error ? err.message : String(err))
    }
  }, [order])

  useEffect(() => {
    void refresh()
    const interval = setInterval(refresh, POLL_INTERVAL_MS)
    return () => clearInterval(interval)
  }, [refresh])

  useEffect(() => {
    // Polled: a key refusal shows up with the lookup that met it.
    const checkAcoustid = () =>
      getImporterStatus()
        .then((s) => setAcoustid(s.acoustid))
        .catch(() => undefined)
    void checkAcoustid()
    const interval = setInterval(checkAcoustid, POLL_INTERVAL_MS)
    getCoverArtMode()
      .then(setCoverArtMode)
      .catch(() => setCoverArtMode('embedded'))
    return () => clearInterval(interval)
  }, [])

  // Each finished upload is nudged into the Incoming list, as Rescan folder would.
  const nudge = useCallback(() => {
    void rescanImportFolder()
      .then(refresh)
      .catch(() => undefined)
  }, [refresh])
  const upload = useUpload(nudge)
  const drop = useFileDrop((transfer) => {
    void droppedFiles(transfer).then(upload.start)
  })

  const groups = useMemo(() => groupIncoming(orderIncoming(pending ?? []), albums), [pending, albums])
  // In the order the list shows them: Incoming albums' members first, then single tracks.
  const incoming = groups.shown

  // Keep the user's selection across refreshes; if it's gone (or nothing was picked yet), fall
  // back to the first Incoming track awaiting review. A member of an Incoming album opens its
  // album panel.
  const picked =
    incoming.find((t) => t.id === selectedId) ??
    incoming.find((t) => incomingState(t) === 'awaiting_review') ??
    null
  const selectedAlbum =
    groups.albums.find((a) => a.id === selectedAlbumId) ??
    (picked ? groups.albums.find((a) => a.members.some((m) => m.id === picked.id)) : undefined) ??
    null
  const selected = selectedAlbum ? null : picked
  // The album panel reloads when one of its members changes (finishes matching, joins, leaves).
  const albumMembersKey = selectedAlbum?.members.map((m) => `${m.id}:${m.status}:${m.updated_at}`).join('|') ?? ''

  function selectTrack(id: string) {
    setSelectedAlbumId(null)
    setOpenMemberId(null)
    setSelectedId(id)
  }

  function selectAlbum(id: string) {
    setSelectedAlbumId(id)
    setOpenMemberId(null)
  }

  function selectMember(albumId: string, memberId: string) {
    setSelectedAlbumId(albumId)
    setOpenMemberId(memberId)
  }

  const pickedIds = pickedSingles(ticked, groups.singles)

  function tick(id: string, on: boolean) {
    setTicked((prev) => (on ? [...prev.filter((t) => t !== id), id] : prev.filter((t) => t !== id)))
  }

  async function reviewAsAlbum() {
    setGrouping(true)
    setError(null)
    try {
      const album = await groupByHand(pickedIds)
      setTicked([])
      setAlbums((prev) => [...prev, album])
      selectAlbum(album.id)
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setGrouping(false)
    }
  }

  function handleTrackUpdated(updated: PendingImport) {
    setPending((prev) => prev?.map((t) => (t.id === updated.id ? updated : t)) ?? prev)
  }

  function handleHandled(handledId: string, warning?: string | null) {
    setAcceptWarning(warning ?? null)
    setSelectedId(nextAwaitingReview(incoming, handledId))
    // Drop it locally right away so the list doesn't show it until the refresh lands.
    setPending((prev) => prev?.filter((t) => t.id !== handledId) ?? prev)
    void refresh()
  }

  async function handleRescan() {
    setRescanning(true)
    setError(null)
    try {
      await rescanImportFolder()
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setRescanning(false)
    }
  }

  if (pending === null) {
    return error ? (
      <p className="text-sm text-danger">{error}</p>
    ) : (
      <p className="text-muted">Loading…</p>
    )
  }

  return (
    <section className="space-y-4" {...drop.handlers}>
      {drop.over && (
        <div className="pointer-events-none fixed inset-0 z-50 flex items-center justify-center bg-surface/80 p-4">
          <p className="rounded border-2 border-dashed border-accent bg-raised px-6 py-8 text-center font-semibold">
            Drop to upload into the import folder
          </p>
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-bold text-fg">Importer</h1>
        <div className="flex flex-wrap gap-2">
          <RecentlyHandled tracks={handled} albums={handledAlbums} onRestored={refresh} />
          <UploadButton disabled={upload.progress !== null} onFiles={(files) => void upload.start(files)} />
          <button type="button" disabled={rescanning} onClick={handleRescan} className={BUTTON_SECONDARY}>
            {rescanning ? 'Rescanning…' : 'Rescan folder'}
          </button>
        </div>
      </div>
      <UploadPanel
        progress={upload.progress}
        skipped={upload.skipped}
        failures={upload.failures}
        onCancel={upload.cancel}
        onDismiss={upload.dismiss}
      />
      <p className="text-muted">
        New tracks from your import folder. Listen, pick the right tags, and add them to your library.
      </p>

      {acoustid?.message && (
        <p className="text-sm text-warning" title={acoustid.detail ?? undefined}>
          {acoustid.message}
        </p>
      )}

      {error && <p className="text-sm text-danger">{error}</p>}

      {acceptWarning && (
        <div role="status" className="flex flex-wrap items-center gap-3 text-sm text-warning">
          <p className="min-w-0 flex-1 break-words">{acceptWarning}</p>
          <button type="button" onClick={() => setAcceptWarning(null)} className={BUTTON_SECONDARY}>
            Dismiss
          </button>
        </div>
      )}

      {incoming.length === 0 ? (
        <EmptyState hint="New files in your import folder show up here on their own. Just added some? Use Rescan folder, or Upload files from this computer." />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-[minmax(14rem,20rem)_minmax(0,1fr)] md:items-start">
          <IncomingList
            groups={groups}
            selectedId={selectedAlbum ? openMemberId : (selected?.id ?? null)}
            selectedAlbumId={selectedAlbum?.id ?? null}
            pickedCandidate={pickedCandidate}
            onSelect={selectTrack}
            onSelectAlbum={selectAlbum}
            onSelectMember={selectMember}
            picked={pickedIds}
            onTick={tick}
            onReviewAsAlbum={() => void reviewAsAlbum()}
            grouping={grouping}
          />
          {selectedAlbum ? (
            <AlbumPanel
              key={selectedAlbum.id}
              albumId={selectedAlbum.id}
              membersKey={albumMembersKey}
              openMemberId={openMemberId}
              onChanged={refresh}
            />
          ) : selected ? (
            <DetailPanel
              key={selected.id}
              track={selected}
              selectedCandidate={selectedCandidate(selected.candidates, pickedCandidate[selected.id])?.id ?? null}
              coverArtMode={coverArtMode}
              onSelectCandidate={(id) => setPickedCandidate((prev) => ({ ...prev, [selected.id]: id }))}
              onTrackUpdated={handleTrackUpdated}
              onHandled={(warning) => handleHandled(selected.id, warning)}
            />
          ) : (
            <EmptyState hint="The tracks on the left are still matching or need a Retry." />
          )}
        </div>
      )}
    </section>
  )
}
