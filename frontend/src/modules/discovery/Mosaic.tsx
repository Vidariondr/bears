import { useState } from 'react'
import { BearMark } from '../../shared/BearMark'

/**
 * A Playlist's picture: a 2×2 grid of its first four distinct track covers, or the bear mark
 * when it has fewer than four. `className` sets the size (e.g. "size-38").
 */
export function Mosaic({ covers, className = '' }: { covers: string[]; className?: string }) {
  // A cover the archive doesn't have leaves its tile blank rather than a broken image.
  const [broken, setBroken] = useState<string[]>([])
  if (covers.length < 4) {
    return (
      <div className={`flex shrink-0 items-center justify-center rounded bg-fg/5 ${className}`}>
        <BearMark className="size-1/2" />
      </div>
    )
  }
  return (
    <div className={`grid shrink-0 grid-cols-2 overflow-hidden rounded bg-fg/5 ${className}`}>
      {covers.slice(0, 4).map((url) =>
        broken.includes(url) ? (
          <span key={url} />
        ) : (
          <img
            key={url}
            src={url}
            alt=""
            loading="lazy"
            className="size-full object-cover"
            onError={() => setBroken((b) => [...b, url])}
          />
        ),
      )}
    </div>
  )
}

/** The "New" mark on a Playlist the user hasn't opened. */
export function NewMark() {
  return (
    <span className="rounded-full bg-accent px-1.5 text-[0.625rem] font-semibold tracking-wide text-accent-fg uppercase">
      New
    </span>
  )
}
