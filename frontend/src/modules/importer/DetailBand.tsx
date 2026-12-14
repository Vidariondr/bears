import { type ReactNode, type RefObject, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { PendingImport } from './api'
import { AudioPlayer } from './AudioPlayer'
import { CoverArt } from './CoverArt'
import { displayName } from './incomingOrder'

// The band stays visible while the detail body scrolls under it. The user isn't sure about this
// yet: to revert, make this an empty string and the band simply scrolls away with the page.
const STICKY = 'sticky top-0 z-10'

/** Where a state's body (ReviewPanel, ErrorPanel) puts its part of the band. */
export type BandSlots = {
  /** Beside the player: the action buttons. */
  actions: HTMLElement | null
  /** Below it: warnings, the Replace confirmation and the manual edit form. */
  notices: HTMLElement | null
}

type Props = {
  track: PendingImport
  coverUrl?: string | null
  onSlots: {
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
 * Header band of the detail panel: cover, title, source path, compact player, then two slots the
 * state's body fills through `BandPortal`. The player lives here, not in the body, so it isn't
 * remounted (and playback stopped) when the Incoming track moves from matching to review.
 * Once stuck it gets a soft shadow on its lower edge so the body visibly slides under it.
 */
export function DetailBand({ track, coverUrl, onSlots }: Props) {
  const sentinel = useRef<HTMLDivElement>(null)
  const stuck = useStuck(sentinel)
  return (
    <>
      <div ref={sentinel} aria-hidden="true" />
      <header
        data-stuck={stuck || undefined}
        className={`${STICKY} flex flex-col gap-2 rounded-t border-b border-line bg-raised p-3 transition-shadow data-stuck:rounded-none data-stuck:shadow-[0_10px_14px_-12px_light-dark(rgb(0_0_0/0.35),rgb(0_0_0/0.9))]`}
      >
        <div className="flex min-w-0 items-center gap-3">
          <CoverArt url={coverUrl} />
          <div className="min-w-0">
            <h2 className="truncate font-semibold">{displayName(track)}</h2>
            <p className="truncate text-xs text-muted" title={track.source_path}>
              {track.source_path}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <AudioPlayer track={track} />
          <div ref={onSlots.actions} className="flex flex-wrap gap-2 empty:hidden" />
        </div>
        <div ref={onSlots.notices} className="flex flex-col gap-2 empty:hidden" />
      </header>
    </>
  )
}

/** Renders `children` into one of the band's slots (nothing until the slot has mounted). */
export function BandPortal({ slot, children }: { slot: HTMLElement | null; children: ReactNode }) {
  return slot ? createPortal(children, slot) : null
}
