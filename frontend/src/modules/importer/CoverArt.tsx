import { useEffect, useState } from 'react'

export function CoverArt({ url, size = 'md' }: { url?: string | null; size?: 'sm' | 'md' }) {
  const [broken, setBroken] = useState(false)
  useEffect(() => setBroken(false), [url])
  const box = size === 'sm' ? 'h-9 w-9' : 'h-12 w-12'
  if (!url || broken) {
    return (
      <div
        className={`${box} flex shrink-0 items-center justify-center rounded bg-bear-brown-100 text-[10px] text-bear-brown-300 dark:bg-bear-brown-700`}
      >
        no art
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
