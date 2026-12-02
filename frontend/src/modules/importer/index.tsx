import { useCallback, useEffect, useState } from 'react'
import { ApiError } from '../../shared/api'
import {
  acceptPending,
  getImporterStatus,
  listPending,
  rejectPending,
  rescanImportFolder,
  searchCandidates,
  type PendingImport,
  type TagsOverride,
  type TrackCandidate,
} from './api'

const POLL_INTERVAL_MS = 5000

type ManualFormState = {
  title: string
  artist: string
  album: string
  album_artist: string
  track: string
  year: string
}

const EMPTY_FORM: ManualFormState = { title: '', artist: '', album: '', album_artist: '', track: '', year: '' }

// Maps a candidate's field to the raw mutagen-style key `existing_tags` uses, so the review
// card can show "what's in the file now" next to "what accepting will write".
const FIELD_MAP: { label: string; candidateKey: keyof TrackCandidate; tagKey: string }[] = [
  { label: 'Title', candidateKey: 'title', tagKey: 'title' },
  { label: 'Artist', candidateKey: 'artist', tagKey: 'artist' },
  { label: 'Album', candidateKey: 'album', tagKey: 'album' },
  { label: 'Album artist', candidateKey: 'album_artist', tagKey: 'albumartist' },
  { label: 'Track', candidateKey: 'track', tagKey: 'tracknumber' },
  { label: 'Year', candidateKey: 'year', tagKey: 'date' },
]

function formFromCandidate(candidate: TrackCandidate | undefined): ManualFormState {
  if (!candidate) return EMPTY_FORM
  return {
    title: candidate.title ?? '',
    artist: candidate.artist ?? '',
    album: candidate.album ?? '',
    album_artist: candidate.album_artist ?? '',
    track: candidate.track != null ? String(candidate.track) : '',
    year: candidate.year != null ? String(candidate.year) : '',
  }
}

// The manual-edit form is a full snapshot of the candidate, so every field is sent explicitly
// (null when blank) rather than only the non-empty ones — otherwise a field the user clears to
// remove it would be silently omitted and the candidate's original value would survive the merge.
function buildOverride(form: ManualFormState): TagsOverride {
  return {
    title: form.title.trim() || null,
    artist: form.artist.trim() || null,
    album: form.album.trim() || null,
    album_artist: form.album_artist.trim() || null,
    track: form.track.trim() && !Number.isNaN(Number(form.track)) ? Number(form.track) : null,
    year: form.year.trim() && !Number.isNaN(Number(form.year)) ? Number(form.year) : null,
  }
}

function CoverArt({ url }: { url?: string | null }) {
  const [broken, setBroken] = useState(false)
  useEffect(() => setBroken(false), [url])
  if (!url || broken) {
    return (
      <div className="h-12 w-12 shrink-0 rounded bg-bear-brown-100 text-center text-[10px] leading-[48px] text-bear-brown-300 dark:bg-bear-brown-700">
        no art
      </div>
    )
  }
  return (
    <img
      src={url}
      onError={() => setBroken(true)}
      alt="cover art"
      className="h-12 w-12 shrink-0 rounded object-cover"
    />
  )
}

export default function ImporterPage() {
  const [pending, setPending] = useState<PendingImport[] | null>(null)
  const [selectedCandidate, setSelectedCandidate] = useState<Record<string, number>>({})
  const [busyId, setBusyId] = useState<string | null>(null)
  const [rescanning, setRescanning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [acoustidEnabled, setAcoustidEnabled] = useState<boolean | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [manualForm, setManualForm] = useState<Record<string, ManualFormState>>({})
  const [searchOpenId, setSearchOpenId] = useState<string | null>(null)
  const [searchQuery, setSearchQuery] = useState<Record<string, string>>({})

  const refresh = useCallback(async () => {
    setPending(await listPending())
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

  async function handleAccept(
    row: PendingImport,
    opts: { force?: boolean; tagsOverride?: TagsOverride } = {},
  ) {
    const candidateIndex = row.candidates.length > 0 ? (selectedCandidate[row.id] ?? 0) : null
    setBusyId(row.id)
    setError(null)
    try {
      await acceptPending(row.id, candidateIndex, opts)
      setEditingId(null)
      await refresh()
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        const confirmed = window.confirm(
          'This looks like it could change a track Navidrome already knows about, which can ' +
            'orphan favorites or playlists. Accept anyway?',
        )
        if (confirmed) {
          await handleAccept(row, { ...opts, force: true })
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

  function openManualEdit(row: PendingImport, candidate: TrackCandidate | undefined) {
    setManualForm((prev) => ({ ...prev, [row.id]: formFromCandidate(candidate) }))
    setEditingId(row.id)
    setSearchOpenId(null)
  }

  function openSearch(row: PendingImport) {
    setSearchQuery((prev) => ({
      ...prev,
      [row.id]: [row.existing_tags.artist, row.existing_tags.title].filter(Boolean).join(' '),
    }))
    setEditingId(null)
    setSearchOpenId(row.id)
  }

  async function handleSearch(row: PendingImport) {
    const query = (searchQuery[row.id] ?? '').trim()
    if (!query) return
    const previousCount = row.candidates.length
    setBusyId(row.id)
    setError(null)
    try {
      const updated = await searchCandidates(row.id, query)
      setPending((prev) => prev?.map((r) => (r.id === updated.id ? updated : r)) ?? prev)
      if (updated.candidates.length > previousCount) {
        setSelectedCandidate((prev) => ({ ...prev, [row.id]: previousCount }))
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setBusyId(null)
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

      {acoustidEnabled === false && (
        <p className="text-sm text-bear-yellow-700 dark:text-bear-yellow-300">
          AcoustID fingerprinting isn't configured — matches rely on iTunes/Deezer text search and the
          file's own tags/filename only. Set <code>BEARS_ACOUSTID_API_KEY</code> to enable it.
        </p>
      )}

      {error && <p className="text-sm text-red-700 dark:text-red-400">{error}</p>}

      {reviewable.length === 0 && (
        <p className="text-sm text-bear-brown-300">Nothing waiting for review.</p>
      )}

      <ul className="space-y-3">
        {reviewable.map((row) => {
          const candidateIndex = selectedCandidate[row.id] ?? 0
          const candidate = row.candidates[candidateIndex]
          const isEditing = editingId === row.id
          const form = manualForm[row.id] ?? EMPTY_FORM

          return (
            <li key={row.id} className="rounded border border-bear-brown-300 p-3">
              <p className="truncate text-xs text-bear-brown-300">{row.source_path}</p>

              <div className="mt-2 flex gap-3">
                <CoverArt url={candidate?.cover_url} />

                <div className="min-w-0 flex-1 space-y-1">
                  {candidate ? (
                    <>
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
                    </>
                  ) : (
                    <p className="text-sm text-bear-brown-300">No candidates found — manual tagging needed.</p>
                  )}

                  <table className="mt-1 w-full text-xs">
                    <thead>
                      <tr className="text-bear-brown-300">
                        <th className="text-left font-normal">Field</th>
                        <th className="text-left font-normal">Current (in file)</th>
                        <th className="text-left font-normal">Proposed (on accept)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {FIELD_MAP.map(({ label, candidateKey, tagKey }) => {
                        const current = row.existing_tags[tagKey] ?? '—'
                        const proposedRaw = candidate?.[candidateKey]
                        const proposed = proposedRaw != null && proposedRaw !== '' ? String(proposedRaw) : '—'
                        const willChange = proposed !== '—' && proposed !== current
                        return (
                          <tr key={label}>
                            <td className="pr-2 text-bear-brown-500">{label}</td>
                            <td className="pr-2">{current}</td>
                            <td className={willChange ? 'font-semibold text-bear-yellow-700 dark:text-bear-yellow-300' : ''}>
                              {proposed}
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              {isEditing && (
                <div className="mt-2 grid grid-cols-2 gap-2 rounded border border-bear-brown-300 p-2 sm:grid-cols-3">
                  {(
                    [
                      ['title', 'Title'],
                      ['artist', 'Artist'],
                      ['album', 'Album'],
                      ['album_artist', 'Album artist'],
                      ['track', 'Track'],
                      ['year', 'Year'],
                    ] as const
                  ).map(([key, label]) => (
                    <label key={key} className="flex flex-col text-xs text-bear-brown-500">
                      {label}
                      <input
                        type={key === 'track' || key === 'year' ? 'number' : 'text'}
                        value={form[key]}
                        onChange={(e) =>
                          setManualForm((prev) => ({
                            ...prev,
                            [row.id]: { ...form, [key]: e.target.value },
                          }))
                        }
                        className="rounded border border-bear-brown-300 bg-transparent px-1 py-0.5 text-sm text-bear-brown-900 dark:text-bear-yellow-100"
                      />
                    </label>
                  ))}
                </div>
              )}

              {searchOpenId === row.id && (
                <div className="mt-2 flex gap-2 rounded border border-bear-brown-300 p-2">
                  <input
                    type="text"
                    value={searchQuery[row.id] ?? ''}
                    onChange={(e) => setSearchQuery((prev) => ({ ...prev, [row.id]: e.target.value }))}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') handleSearch(row)
                    }}
                    placeholder="Search artist/title…"
                    className="min-w-0 flex-1 rounded border border-bear-brown-300 bg-transparent px-1 py-0.5 text-sm text-bear-brown-900 dark:text-bear-yellow-100"
                  />
                  <button
                    type="button"
                    disabled={busyId === row.id}
                    onClick={() => handleSearch(row)}
                    className="rounded bg-bear-yellow-500 px-2 py-1 text-xs font-semibold text-bear-brown-900 hover:bg-bear-yellow-300 disabled:opacity-50"
                  >
                    Search
                  </button>
                  <button
                    type="button"
                    onClick={() => setSearchOpenId(null)}
                    className="rounded border border-bear-brown-300 px-2 py-1 text-xs hover:bg-bear-brown-100"
                  >
                    Cancel
                  </button>
                </div>
              )}

              <div className="mt-2 flex gap-2">
                {isEditing ? (
                  <>
                    <button
                      type="button"
                      disabled={busyId === row.id}
                      onClick={() => handleAccept(row, { tagsOverride: buildOverride(form) })}
                      className="rounded bg-bear-yellow-500 px-2 py-1 text-xs font-semibold text-bear-brown-900 hover:bg-bear-yellow-300 disabled:opacity-50"
                    >
                      Save &amp; Accept
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditingId(null)}
                      className="rounded border border-bear-brown-300 px-2 py-1 text-xs hover:bg-bear-brown-100"
                    >
                      Cancel
                    </button>
                  </>
                ) : (
                  <>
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
                    <button
                      type="button"
                      disabled={busyId === row.id}
                      onClick={() => openManualEdit(row, candidate)}
                      className="rounded border border-bear-brown-300 px-2 py-1 text-xs hover:bg-bear-brown-100 disabled:opacity-50"
                    >
                      Edit manually
                    </button>
                    <button
                      type="button"
                      disabled={busyId === row.id}
                      onClick={() => openSearch(row)}
                      className="rounded border border-bear-brown-300 px-2 py-1 text-xs hover:bg-bear-brown-100 disabled:opacity-50"
                    >
                      Search
                    </button>
                  </>
                )}
              </div>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
