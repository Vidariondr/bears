import { useState } from 'react'
import { ApiError } from '../../shared/api'
import {
  acceptPending,
  rejectPending,
  searchCandidates,
  type PendingImport,
  type TagsOverride,
} from './api'
import { CandidateList } from './CandidateList'
import { ExistingAlbumDetails } from './ExistingAlbumDetails'
import { isAcceptable } from './formats'
import { isNoMatchFound } from './incomingOrder'
import { LibraryTargetWarning } from './LibraryTargetWarning'
import { ManualEditForm } from './ManualEditForm'
import { NoMatchFound } from './NoMatchFound'
import { ReplaceConfirmation } from './ReplaceConfirmation'
import { TagComparison } from './TagComparison'
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from './tagFields'

type Props = {
  track: PendingImport
  selectedIndex: number
  onSelectCandidate: (index: number) => void
  /** A search appended Candidates; the page swaps in the updated Incoming track. */
  onTrackUpdated: (track: PendingImport) => void
  /** The Incoming track was accepted or rejected; the page advances to the next one. */
  onHandled: () => void
}

// FastAPI errors come back as `{"detail": "..."}`; fall back to the raw text.
export function errorDetail(err: unknown): string {
  if (!(err instanceof Error)) return String(err)
  try {
    const parsed = JSON.parse(err.message)
    if (typeof parsed?.detail === 'string') return parsed.detail
  } catch {
    // not JSON
  }
  return err.message
}

type AcceptOpts = { tagsOverride?: TagsOverride }

/** Detail panel body for an Incoming track awaiting review. Remount (via `key`) per track. */
export function ReviewPanel({ track, selectedIndex, onSelectCandidate, onTrackUpdated, onHandled }: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)
  const [conflict, setConflict] = useState<{ reason: string; opts: AcceptOpts } | null>(null)
  // Live manual-edit tags, so the "already in your library" warning follows the form.
  const [editOverride, setEditOverride] = useState<TagsOverride | null>(null)

  const candidate = track.candidates[selectedIndex]
  const noMatch = isNoMatchFound(track)
  const acceptable = isAcceptable(track.source_path)

  async function accept(opts: AcceptOpts, force = false) {
    const candidateIndex = track.candidates.length > 0 ? selectedIndex : null
    setBusy(true)
    setError(null)
    try {
      await acceptPending(track.id, candidateIndex, { ...opts, force })
      setConflict(null)
      onHandled()
    } catch (err) {
      if (err instanceof ApiError && err.status === 409 && !force) {
        setConflict({ reason: errorDetail(err), opts })
      } else {
        setError(errorDetail(err))
      }
    } finally {
      setBusy(false)
    }
  }

  async function reject() {
    setBusy(true)
    setError(null)
    try {
      await rejectPending(track.id)
      onHandled()
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setBusy(false)
    }
  }

  async function search(query: string) {
    const previousCount = track.candidates.length
    setBusy(true)
    setError(null)
    try {
      const updated = await searchCandidates(track.id, query)
      onTrackUpdated(updated)
      // Results are appended, so existing indexes stay valid; jump to the first new Candidate.
      if (updated.candidates.length > previousCount) onSelectCandidate(previousCount)
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-3">
      {noMatch && !editing && !conflict && (
        <NoMatchFound busy={busy} onEnterManually={acceptable ? () => setEditing(true) : undefined} onSearch={search} />
      )}

      <CandidateList
        candidates={track.candidates}
        selectedIndex={selectedIndex}
        onSelect={(i) => {
          onSelectCandidate(i)
          setConflict(null)
        }}
        onSearch={search}
        busy={busy}
      />

      <TagComparison existingTags={track.existing_tags} candidate={candidate} />

      <ExistingAlbumDetails candidate={candidate} />

      {candidate && acceptable && (
        <LibraryTargetWarning
          trackId={track.id}
          candidateIndex={selectedIndex}
          tagsOverride={editing ? (editOverride ?? undefined) : undefined}
        />
      )}

      {error && <p className="text-sm text-red-700 dark:text-red-400">{error}</p>}

      {conflict ? (
        <ReplaceConfirmation
          reason={conflict.reason}
          busy={busy}
          onReplace={() => accept(conflict.opts, true)}
          onCancel={() => setConflict(null)}
        />
      ) : editing ? (
        <ManualEditForm
          seed={candidate}
          busy={busy}
          onSaveAndAccept={(override) => accept({ tagsOverride: override })}
          onCancel={() => {
            setEditing(false)
            setEditOverride(null)
          }}
          onChange={setEditOverride}
        />
      ) : (
        <div className="space-y-2">
          {!acceptable && (
            <p className="text-sm text-bear-brown-500 dark:text-bear-brown-300">
              WAV and AIFF files can't hold tags, so they can't be added to your library. Convert it to
              FLAC and drop it back in the import folder, or Reject it.
            </p>
          )}
        <div className="flex flex-wrap gap-2">
          {acceptable && (
            <button
              type="button"
              disabled={busy || !candidate}
              onClick={() => accept({})}
              className={noMatch ? BUTTON_SECONDARY : BUTTON_PRIMARY}
            >
              Accept
            </button>
          )}
          <button
            type="button"
            disabled={busy}
            onClick={reject}
            title="Not the right song, or a bad rip"
            className={BUTTON_SECONDARY}
          >
            Reject
          </button>
          {acceptable && (
            <button type="button" disabled={busy} onClick={() => setEditing(true)} className={BUTTON_SECONDARY}>
              Edit manually
            </button>
          )}
        </div>
        </div>
      )}
    </div>
  )
}
