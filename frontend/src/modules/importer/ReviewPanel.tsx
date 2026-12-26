import { useEffect, useState } from 'react'
import { ApiError } from '../../shared/api'
import {
  acceptPending,
  rejectPending,
  searchCandidates,
  type LibraryTarget,
  type PendingImport,
  type TagsOverride,
} from './api'
import { CandidateList } from './CandidateList'
import { BandPortal, type BandSlots } from './DetailBand'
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
  /** The detail panel's header band (the actions) and the notices right under it (their warnings,
   * the Replace confirmation and the manual edit form). */
  slots: BandSlots
  /** The selected Candidate's id; null without Candidates. */
  selectedId: string | null
  onSelectCandidate: (id: string) => void
  /** A search appended Candidates; the page swaps in the updated Incoming track. */
  onTrackUpdated: (track: PendingImport) => void
  /** Where Accept would put the track (DetailPanel fetches it for the band too). */
  target: LibraryTarget | null
  /** The manual-edit form's live tags while it's open, null once closed: they change where the
   * track would land, so the "already in your library" warning and the band's cover follow them. */
  onTagsOverride: (override: TagsOverride | null) => void
  /** The manual-edit form's live tags (null while it's closed): the tag comparison shows them. */
  tagsOverride: TagsOverride | null
  /** The Incoming track was accepted or rejected; the page advances to the next one. `warning`
   * is something the user should still hear about (e.g. it went in without its cover). */
  onHandled: (warning?: string | null) => void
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
export function ReviewPanel({
  track,
  slots,
  selectedId,
  onSelectCandidate,
  onTrackUpdated,
  onHandled,
  target,
  onTagsOverride,
  tagsOverride,
}: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)
  const [conflict, setConflict] = useState<{ message: string; opts: AcceptOpts } | null>(null)

  // These open under the band in answer to a band action, which may have been clicked while
  // scrolled down: bring them into view. Not the "already in your library" warning, which follows
  // Candidate clicks in the body and shouldn't yank the page.
  const { revealNotices } = slots
  useEffect(() => {
    if (error || editing || conflict) revealNotices()
  }, [error, editing, conflict, revealNotices])

  const candidate = track.candidates.find((c) => c.id === selectedId)
  const noMatch = isNoMatchFound(track)
  const acceptable = isAcceptable(track.source_path)
  // A Replacement Candidate keeps the Library track's tags (nothing to edit), and its Accept waits
  // while that track has a Pending move.
  const replacement = candidate?.replacement ?? null
  const waiting = replacement?.waiting ?? null

  async function accept(opts: AcceptOpts, force = false) {
    setBusy(true)
    setError(null)
    try {
      const accepted = await acceptPending(track.id, candidate?.id ?? null, { ...opts, force })
      setConflict(null)
      onHandled(accepted.warning)
    } catch (err) {
      // A 409 is the "already in your library" one, unless the Candidate is gone (stale page) or a
      // Replacement can't be done now.
      if (
        err instanceof ApiError &&
        err.status === 409 &&
        err.code !== 'candidate_gone' &&
        err.code !== 'replacement_refused' &&
        !force
      ) {
        setConflict({ message: errorDetail(err), opts })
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
    const previousIds = new Set(track.candidates.map((c) => c.id))
    setBusy(true)
    setError(null)
    try {
      const updated = await searchCandidates(track.id, query)
      onTrackUpdated(updated)
      // Jump to the first new Candidate.
      const added = updated.candidates.find((c) => !previousIds.has(c.id))
      if (added) onSelectCandidate(added.id)
    } catch (err) {
      setError(errorDetail(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <BandPortal slot={slots.actions}>
        {!conflict && !editing && (
          <>
            {acceptable && (
              <button
                type="button"
                disabled={busy || !candidate || waiting != null}
                title={waiting ?? undefined}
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
              <button
                type="button"
                disabled={busy || replacement != null}
                title={replacement ? "A replacement keeps the Library track's tags" : undefined}
                onClick={() => setEditing(true)}
                className={BUTTON_SECONDARY}
              >
                Edit tags
              </button>
            )}
          </>
        )}
      </BandPortal>

      <BandPortal slot={slots.notices}>
        {track.review_warnings?.map((warning) => (
          <p
            key={warning}
            role="status"
            className="rounded border border-warning/60 bg-warning/10 p-2 text-sm text-fg"
          >
            {warning}
          </p>
        ))}

        {candidate && acceptable && (
          <LibraryTargetWarning target={target} />
        )}

        {waiting && (
          <p className="text-sm text-muted">
            {waiting}: Accept is available once the Library track's move is done.
          </p>
        )}

        {error && <p className="text-sm text-danger">{error}</p>}

        {conflict ? (
          <ReplaceConfirmation
            message={conflict.message}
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
              onTagsOverride(null)
            }}
            onChange={onTagsOverride}
          />
        ) : (
          !acceptable && (
            <p className="text-sm text-muted">
              WAV and AIFF files can't hold tags, so they can't be added to your library. Convert it to
              FLAC and drop it back in the import folder, or Reject it.
            </p>
          )
        )}
      </BandPortal>

      {/* Two columns once the detail body itself is wide enough: a container query, since the
          Incoming list already takes part of the page width. */}
      <div className="@container">
        <div className="grid grid-cols-1 gap-3 @2xl:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] @2xl:items-start">
          <div className="min-w-0 space-y-2">
            <h3 className="text-sm font-semibold">Candidates</h3>
            {noMatch && !editing && !conflict && (
              <NoMatchFound
                busy={busy}
                onEnterManually={acceptable ? () => setEditing(true) : undefined}
                onSearch={search}
              />
            )}

            <CandidateList
              candidates={track.candidates}
              selectedId={selectedId}
              onSelect={(id) => {
                onSelectCandidate(id)
                setConflict(null)
              }}
              onSearch={search}
              busy={busy}
            />
          </div>

          <div className="min-w-0 space-y-2">
            <h3 className="text-sm font-semibold">Tags</h3>
            <TagComparison
              existingTags={track.existing_tags}
              candidate={candidate}
              override={editing ? tagsOverride : null}
            />
            <ExistingAlbumDetails candidate={candidate} />
          </div>
        </div>
      </div>
    </>
  )
}
