import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  getImporterStatus,
  listPending,
  listRecentlyHandled,
  rescanImportFolder,
  type PendingImport,
} from './api'
import { DetailPanel } from './DetailPanel'
import { IncomingList } from './IncomingList'
import { incomingState, nextAwaitingReview, orderIncoming } from './incomingOrder'
import { RecentlyHandled } from './RecentlyHandled'
import { BUTTON_SECONDARY } from './tagFields'

const POLL_INTERVAL_MS = 5000

export default function ImporterPage() {
  const [pending, setPending] = useState<PendingImport[] | null>(null)
  const [handled, setHandled] = useState<PendingImport[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  // Selected Candidate index per Incoming track; safe to keep across refreshes because the
  // Candidate list is append-only.
  const [selectedCandidate, setSelectedCandidate] = useState<Record<string, number>>({})
  const [rescanning, setRescanning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [acoustidEnabled, setAcoustidEnabled] = useState<boolean | null>(null)

  const refresh = useCallback(async () => {
    try {
      const [pendingList, handledList] = await Promise.all([listPending(), listRecentlyHandled()])
      setPending(pendingList)
      setHandled(handledList)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }, [])

  useEffect(() => {
    refresh()
    const interval = setInterval(refresh, POLL_INTERVAL_MS)
    return () => clearInterval(interval)
  }, [refresh])

  useEffect(() => {
    getImporterStatus()
      .then((s) => setAcoustidEnabled(s.acoustid_enabled))
      .catch(() => setAcoustidEnabled(null))
  }, [])

  const incoming = useMemo(() => orderIncoming(pending ?? []), [pending])

  // Keep the user's selection across refreshes; if it's gone (or nothing was picked yet), fall
  // back to the first Incoming track awaiting review.
  const selected =
    incoming.find((t) => t.id === selectedId) ??
    incoming.find((t) => incomingState(t) === 'awaiting_review') ??
    null

  function handleTrackUpdated(updated: PendingImport) {
    setPending((prev) => prev?.map((t) => (t.id === updated.id ? updated : t)) ?? prev)
  }

  function handleHandled(handledId: string) {
    setSelectedId(nextAwaitingReview(incoming, handledId))
    // Drop it locally right away so the list doesn't show it until the refresh lands.
    setPending((prev) => prev?.filter((t) => t.id !== handledId) ?? prev)
    refresh()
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
      <p className="text-sm text-red-700 dark:text-red-400">{error}</p>
    ) : (
      <p className="text-bear-brown-500">Loading…</p>
    )
  }

  return (
    <section className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <h1 className="text-2xl font-bold text-bear-brown-700 dark:text-bear-yellow-300">Importer</h1>
        <button type="button" disabled={rescanning} onClick={handleRescan} className={BUTTON_SECONDARY}>
          {rescanning ? 'Rescanning…' : 'Rescan folder'}
        </button>
      </div>
      <p className="text-bear-brown-500">
        Incoming tracks from the import folder, matched against AcoustID/MusicBrainz/iTunes/Deezer. Pick a
        Candidate and check the proposed tags before you Accept.
      </p>

      {acoustidEnabled === false && (
        <p className="text-sm text-bear-yellow-700 dark:text-bear-yellow-300">
          AcoustID fingerprinting isn't configured — matches rely on iTunes/Deezer text search and the
          file's own tags/filename only. Set <code>BEARS_ACOUSTID_API_KEY</code> to enable it.
        </p>
      )}

      {error && <p className="text-sm text-red-700 dark:text-red-400">{error}</p>}

      <div className="grid gap-4 md:grid-cols-[minmax(14rem,20rem)_minmax(0,1fr)] md:items-start">
        <IncomingList tracks={incoming} selectedId={selected?.id ?? null} onSelect={setSelectedId} />
        {selected ? (
          <DetailPanel
            track={selected}
            selectedCandidate={selectedCandidate[selected.id] ?? 0}
            onSelectCandidate={(i) => setSelectedCandidate((prev) => ({ ...prev, [selected.id]: i }))}
            onTrackUpdated={handleTrackUpdated}
            onHandled={() => handleHandled(selected.id)}
          />
        ) : (
          <p className="text-sm text-bear-brown-300">Nothing waiting for review.</p>
        )}
      </div>

      <RecentlyHandled tracks={handled} onRestored={refresh} />
    </section>
  )
}
