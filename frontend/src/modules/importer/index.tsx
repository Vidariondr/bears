import { useCallback, useEffect, useState } from 'react'
import { ApiError } from '../../shared/api'
import { acceptPending, listPending, rejectPending, rescanImportFolder, type PendingImport } from './api'

const POLL_INTERVAL_MS = 5000

export default function ImporterPage() {
  const [pending, setPending] = useState<PendingImport[] | null>(null)
  const [selectedCandidate, setSelectedCandidate] = useState<Record<string, number>>({})
  const [busyId, setBusyId] = useState<string | null>(null)
  const [rescanning, setRescanning] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    setPending(await listPending())
  }, [])

  useEffect(() => {
    refresh()
    const interval = setInterval(refresh, POLL_INTERVAL_MS)
    return () => clearInterval(interval)
  }, [refresh])

  async function handleAccept(row: PendingImport, force = false) {
    setBusyId(row.id)
    setError(null)
    try {
      await acceptPending(row.id, selectedCandidate[row.id] ?? 0, force)
      await refresh()
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        const confirmed = window.confirm(
          'This looks like it could change a track Navidrome already knows about, which can ' +
            'orphan favorites or playlists. Accept anyway?',
        )
        if (confirmed) {
          await handleAccept(row, true)
          return
        }
      } else {
        setError(err instanceof Error ? err.message : String(err))
      }
    } finally {
      setBusyId(null)
    }
  }

  async function handleReject(row: PendingImport) {
    setBusyId(row.id)
    setError(null)
    try {
      await rejectPending(row.id)
      await refresh()
    } finally {
      setBusyId(null)
    }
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
    return <p className="text-bear-brown-500">Loading…</p>
  }

  const reviewable = pending.filter((row) => row.status === 'needs_review')

  return (
    <section className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <h1 className="text-2xl font-bold text-bear-brown-700 dark:text-bear-yellow-300">Importer</h1>
        <button
          type="button"
          disabled={rescanning}
          onClick={handleRescan}
          className="rounded border border-bear-brown-300 px-2 py-1 text-xs hover:bg-bear-brown-100 disabled:opacity-50"
        >
          {rescanning ? 'Rescanning…' : 'Rescan folder'}
        </button>
      </div>
      <p className="text-bear-brown-500">
        Files detected in the import folder, matched against AcoustID/MusicBrainz/iTunes/Deezer.
        Review the proposed tags before accepting.
      </p>

      {error && <p className="text-sm text-red-700 dark:text-red-400">{error}</p>}

      {reviewable.length === 0 && (
        <p className="text-sm text-bear-brown-300">Nothing waiting for review.</p>
      )}

      <ul className="space-y-3">
        {reviewable.map((row) => {
          const candidateIndex = selectedCandidate[row.id] ?? 0
          const candidate = row.candidates[candidateIndex]
          return (
            <li key={row.id} className="rounded border border-bear-brown-300 p-3">
              <p className="truncate text-xs text-bear-brown-300">{row.source_path}</p>

              {candidate ? (
                <div className="mt-1 space-y-1">
                  <p className="font-medium">
                    {candidate.title ?? '(unknown title)'} — {candidate.artist ?? '(unknown artist)'}
                  </p>
                  <p className="text-sm text-bear-brown-500">
                    {candidate.album ?? '(unknown album)'}
                    {candidate.track ? ` · track ${candidate.track}` : ''}
                  </p>
                  <p className="text-xs text-bear-brown-300">
                    source: {candidate.source} · confidence: {Math.round(candidate.confidence * 100)}%
                    {candidate.fits_existing_album &&
                      ` · adds to existing album (${candidate.existing_album_track_count} tracks already there)`}
                  </p>

                  {row.candidates.length > 1 && (
                    <select
                      className="rounded border border-bear-brown-300 bg-transparent text-xs"
                      value={candidateIndex}
                      onChange={(e) =>
                        setSelectedCandidate((prev) => ({ ...prev, [row.id]: Number(e.target.value) }))
                      }
                    >
                      {row.candidates.map((c, i) => (
                        <option key={i} value={i}>
                          {c.source}: {c.title ?? '?'} — {c.artist ?? '?'}
                        </option>
                      ))}
                    </select>
                  )}
                </div>
              ) : (
                <p className="mt-1 text-sm text-bear-brown-300">
                  No candidates found — manual tagging needed.
                </p>
              )}

              <div className="mt-2 flex gap-2">
                <button
                  type="button"
                  disabled={busyId === row.id || !candidate}
                  onClick={() => handleAccept(row)}
                  className="rounded bg-bear-yellow-500 px-2 py-1 text-xs font-semibold text-bear-brown-900 hover:bg-bear-yellow-300 disabled:opacity-50"
                >
                  Accept
                </button>
                <button
                  type="button"
                  disabled={busyId === row.id}
                  onClick={() => handleReject(row)}
                  className="rounded border border-bear-brown-300 px-2 py-1 text-xs hover:bg-bear-brown-100 disabled:opacity-50"
                >
                  Reject
                </button>
              </div>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
