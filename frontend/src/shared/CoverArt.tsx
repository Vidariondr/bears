import { useState } from 'react'

type Props = {
  url?: string | null
  /** sm/md: rows; lg: tiles; card: Search cards (size-38); xl: a page header (size-40). */
  size?: 'sm' | 'md' | 'lg' | 'card' | 'xl'
  /** The image loaded; gets its natural size (the cover's real resolution). */
  onLoad?: (width: number, height: number) => void
  /** The image failed to load, so the no-cover placeholder shows instead. */
  onBroken?: () => void
}

export function CoverArt({ url, size = 'md', onLoad, onBroken }: Props) {
  // Remembers which URL failed rather than a flag reset by an effect: an image that fails fast
  // (a cached 404, a bad data URI) can error before an effect would run, and the reset would
  // then bring the broken image back.
  const [brokenUrl, setBrokenUrl] = useState<string | null>(null)
  const broken = url != null && url === brokenUrl
  const box = { sm: 'h-9 w-9', md: 'h-12 w-12', lg: 'size-28', card: 'size-38', xl: 'size-40' }[size]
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
      onLoad={(e) => onLoad?.(e.currentTarget.naturalWidth, e.currentTarget.naturalHeight)}
      onError={() => {
        setBrokenUrl(url)
        onBroken?.()
      }}
      alt="cover art"
      className={`${box} shrink-0 rounded object-cover`}
    />
  )
}
