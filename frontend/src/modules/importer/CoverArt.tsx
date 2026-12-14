import { useEffect, useState } from 'react'

export function CoverArt({ url, size = 'md' }: { url?: string | null; size?: 'sm' | 'md' }) {
  const [broken, setBroken] = useState(false)
  useEffect(() => setBroken(false), [url])
  const box = size === 'sm' ? 'h-9 w-9' : 'h-12 w-12'
  if (!url || broken) {
    // No cover: a faint record (grooves + label) instead of text, so it reads as "no art" at a
    // glance without competing with real covers.
    return (
      <div
        role="img"
        aria-label="No cover art"
        className={`${box} flex shrink-0 items-center justify-center rounded bg-fg/5 text-muted/60 ring-1 ring-line ring-inset`}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true" className="size-3/5">
          <circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" strokeWidth="1.5" />
          <circle cx="12" cy="12" r="6.5" fill="none" stroke="currentColor" strokeWidth="0.75" />
          <circle cx="12" cy="12" r="2.5" fill="currentColor" />
        </svg>
      </div>
    )
  }
  return (
    <img
      src={url}
      onError={() => setBroken(true)}
      alt="cover art"
      className={`${box} shrink-0 rounded object-cover`}
    />
  )
}
