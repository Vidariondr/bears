import { type ReactNode, type RefObject, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { folderCoverUrl, pendingAudioUrl, type CoverArtMode, type LibraryTarget, type PendingImport, type TagsOverride } from './api'
import { AudioPlayer } from '../../shared/AudioPlayer'
import { isPreviewable } from '../../shared/formats'
import { ChangeCover } from './ChangeCover'
import { useCoverPreview } from './CoverPreview'
import { fileFacts } from './fileFacts'
import { displayName } from './incomingOrder'

// The band stays visible while the detail body scrolls under it. The user isn't sure about this
// yet: to revert, make this an empty string and the band simply scrolls away with the page.
const STICKY = 'sticky top-0 z-10'

/** Where a state's body (ReviewPanel, ErrorPanel) puts its part of the band. */
export type BandSlots = {
  /** Above the player, in the sticky band: the action buttons. */
  actions: HTMLElement | null
  /** Right under the band, scrolling with the body: warnings, errors, the Replace confirmation and
   * the manual edit form. Kept out of the sticky part so a tall form can't make the band taller
   * than a phone screen and cover the body. */
  notices: HTMLElement | null
  /** Scrolls the notices back into view if they're hidden under the stuck band, e.g. after an
   * action clicked while scrolled down opened the Replace confirmation or the edit form. */
  revealNotices: () => void
}

type Props = {
  track: PendingImport
  /** The selected Candidate's id, whose cover (and album) Accept uses; null without Candidates. */
  candidateId: string | null
  coverArtMode: CoverArtMode
  /** Where Accept would put the track (null while it loads): its album folder's Folder cover is the
   * one the preview and Change cover show, manual-edit tags included. */
  libraryTarget: LibraryTarget | null
  /** The manual-edit form's live tags, null when it's closed. */
  tagsOverride: TagsOverride | null
  /** Caption the cover with what Accept will do with it, and offer Change cover (only while
   * awaiting review). */
  showCoverCaption: boolean
  /** Change cover picked or cleared the Chosen cover; the page swaps in the updated track. */
  onTrackUpdated: (track: PendingImport) => void
  onSlots: {
    band: (el: HTMLElement | null) => void
    actions: (el: HTMLElement | null) => void
    notices: (el: HTMLElement | null) => void
  }
}

/** True once `sentinel` (placed right above the band) has scrolled out above the viewport,
 * i.e. the band is stuck to the top. */
function useStuck(sentinel: RefObject<HTMLElement | null>) {
  const [stuck, setStuck] = useState(false)
  useEffect(() => {
    const el = sentinel.current
    if (!el) return
    const observer = new IntersectionObserver(([entry]) =>
      setStuck(!entry.isIntersecting && entry.boundingClientRect.top < 0),
    )
    observer.observe(el)
    return () => observer.disconnect()
  }, [sentinel])
  return stuck
}

/**
 * Header band of the detail panel, laid out like the album panel's: the cover Accept will produce
 * with its caption and Change cover; beside it the file name (its path on hover), artist · format
 * · length, the actions slot and the compact player. The state's body fills the two slots
 * through `BandPortal`. Only the actions slot is in the sticky part; the notices
 * slot sits right under the band and scrolls with the body. The player lives here, not in the body, so it isn't
 * remounted (and playback stopped) when the Incoming track moves from matching to review.
 * Once stuck it gets a soft shadow on its lower edge so the body visibly slides under it.
 */
export function DetailBand({
  track,
  candidateId,
  coverArtMode,
  libraryTarget,
  tagsOverride,
  showCoverCaption,
  onTrackUpdated,
  onSlots,
}: Props) {
  const sentinel = useRef<HTMLDivElement>(null)
  const stuck = useStuck(sentinel)
  // The album folder Accept will use: the library target's once it's in, until then the
  // Candidate's own Existing album.
  const folderCoverName = libraryTarget
    ? libraryTarget.folder_cover
    : track.candidates.find((c) => c.id === candidateId)?.folder_cover
  const folderCover =
    folderCoverName && candidateId !== null ? folderCoverUrl(track.id, candidateId, tagsOverride) : null
  const cover = useCoverPreview(track, candidateId, coverArtMode, folderCover)
  return (
    <>
      <div ref={sentinel} aria-hidden="true" />
      <header
        ref={onSlots.band}
        data-stuck={stuck || undefined}
        className={`${STICKY} flex flex-col gap-2 rounded-t border-b border-line bg-raised p-3 transition-shadow data-stuck:rounded-none data-stuck:shadow-[0_10px_14px_-12px_light-dark(rgb(0_0_0/0.35),rgb(0_0_0/0.9))]`}
      >
        <div className="flex min-w-0 items-start gap-3">
          <div className="flex w-28 shrink-0 flex-col items-start gap-1">
            {cover.image}
            {showCoverCaption && (
              <>
                <p className="text-xs text-muted" title={cover.source} data-cover-caption>
                  {cover.caption}
                </p>
                {cover.warning && (
                  <p className="text-xs text-warning" data-cover-warning>
                    {cover.warning}
                  </p>
                )}
                <ChangeCover
                  track={track}
                  candidateId={candidateId}
                  folderCover={folderCover}
                  tagsOverride={tagsOverride}
                  onTrackUpdated={onTrackUpdated}
                />
              </>
            )}
          </div>
          <div className="flex min-w-0 flex-1 flex-col gap-2">
            <div className="min-w-0">
              <h2 className="truncate text-lg font-semibold" title={track.source_path}>
                {displayName(track)}
              </h2>
              <p className="truncate text-sm text-muted" data-file-facts>
                {fileFacts(track)}
              </p>
            </div>
            <div ref={onSlots.actions} className="flex flex-wrap gap-2 empty:hidden" />
            <AudioPlayer src={pendingAudioUrl(track.id)} previewable={isPreviewable(track.source_path)} />
          </div>
        </div>
      </header>
      <div ref={onSlots.notices} className="flex flex-col gap-2 px-3 pt-3 empty:hidden" />
    </>
  )
}

/** Renders `children` into one of the band's slots (nothing until the slot has mounted). */
export function BandPortal({ slot, children }: { slot: HTMLElement | null; children: ReactNode }) {
  return slot ? createPortal(children, slot) : null
}
